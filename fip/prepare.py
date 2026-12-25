"""Build a local research cache from the seven licensed CSV exports."""

import duckdb


def open_session(raw, cache):
    db = duckdb.connect(
        config={"threads": 4, "memory_limit": "3GB", "preserve_insertion_order": False}
    )
    q = db.execute
    q("set enable_progress_bar=false")

    def src(name):
        file = (raw / name).resolve().as_posix().replace("'", "''")
        return f"read_csv('{file}',header=true,all_varchar=true,delim=',',sample_size=2000)"

    def save(name, sql):
        print("Building", name, flush=True)
        target = (cache / (name + ".parquet")).resolve().as_posix().replace("'", "''")
        q(f"copy ({sql}) to '{target}' (format parquet,compression zstd)")
        q(f"create or replace view {name} as select * from '{target}'")

    return db, src, save


def daily_returns(session):
    db, src, save = session
    q = db.execute
    for year, name in [(1925, "Stock1925-1999.csv"), (2000, "Stock2000-2025.csv")]:
        save(
            "day" + str(year),
            f"""select permno::integer permno,dlycaldt::date dlycaldt,
            dlyret::double dlyret, tradingstatusflg, dlyprc::double dlyprc,dlyvol::double dlyvol
            from {src(name)}""",
        )
    # Deduplicate within each security block and verify one observation per stock-day.
    blocks = []
    for i in range(2, 19):
        name = f"block_{i}"
        save(
            name,
            f"""select distinct * from (select * from day1925 union all select * from day2000)
            where permno between {i * 5000} and {i * 5000 + 4999}""",
        )
        assert not q(
            f"select 1 from {name} group by permno,dlycaldt having count(*)>1 limit 1"
        ).fetchone()
        blocks.append("select * from " + name)
    for name in ["day1925", "day2000"]:
        assert not q(
            f"select 1 from {name} where permno not between 10000 and 94999 limit 1"
        ).fetchone()
    q("create view days as " + " union all ".join(blocks))
    save(
        "daily_stats",
        """select permno,last_day(dlycaldt) eom,count(*) nrows,count(dlyret) nvalid,
        countif(dlyret>0) npos,countif(dlyret<0) nneg,countif(dlyret=0) nzero,
        product(1+dlyret)-1 compounded from days group by all""",
    )


def monthly_panel(session):
    db, src, save = session
    q = db.execute
    save(
        "stock_panel",
        f"""with m as (select distinct permno::integer permno,mthcaldt::date mthcaldt,
        last_day(mthcaldt::date) eom,mthprc::double mthprc,mthret::double mthret,mthcap::double mthcap,
        primaryexch,mthdelflg,abs(mthprc::double)>=5 price5_close,
        coalesce(usincflg='Y' and securitytype='EQTY' and securitysubtype='COM' and sharetype='NS'
        and issuertype in ('CORP','ACOR') and primaryexch in ('N','A','Q') and conditionaltype='RW'
        and tradingstatusflg='A',false) common_close from {src("StockMonth1925-2025.csv")})
        select * from m full join daily_stats using(permno,eom)""",
    )
    save(
        "annual_links",
        f"""with a as (select row_number() over() rid,gvkey,datadate::date datadate,
        indfmt,datafmt,consol,make_date(year(datadate::date)+1,7,1) july_from,
        coalesce(seq::double,ceq::double+pstk::double,"at"::double-lt::double)+coalesce(txditc::double,0)
        -coalesce(pstkrv::double,pstkl::double,pstk::double,0) be_proxy
        from {src("Compustat_Annual1950-2025.csv")}),
        l as (select gvkey,lpermno::int permno,nullif(linkdt,'B')::date lo,nullif(linkenddt,'E')::date hi
        from {src("Linking Table.csv")} where linktype in ('LC','LU') and linkprim in ('P','C'))
        select a.*,l.permno,count(l.permno) over(partition by rid) link_count
        from a left join l on a.gvkey=l.gvkey and a.datadate between coalesce(lo,date '1900-01-01')
        and coalesce(hi,date '9999-12-31')""",
    )


def reconcile_exits(session):
    db, src, save = session
    q = db.execute
    # Reconcile the two event sources before adding a single exit to the daily tape.
    q(
        """create or replace temp table di as select * replace(permno::int as permno,
    delistingdt::date as delistingdt,deldlydt::date as deldlydt,delret::double as delret,
    delnextdt::date as delnextdt,delamtdt::date as delamtdt,deldivamt::double as deldivamt,
    delnextprc::double as delnextprc,deldtprc::double as deldtprc) from """
        + src("CRSP_Delisting_Information.csv")
    )
    q(
        """create or replace temp table dd as select permno::int as permno,dlycaldt::date as deldlydt,
    dlyprevdt::date as prev_dt,dlyret::double as event_daily,dlyretx::double as event_retx,
    dlyretmissflg as daily_missing,dlydelflg as flag,count(*) as raw_rows from """
        + src("CRSP_Delisting1925-2026.csv")
        + " group by all"
    )

    def zero(sql):
        assert q(sql).fetchone()[0] == 0, sql

    zero("select count(*)-count(distinct (permno,deldlydt)) from dd")
    zero("select count(*)-count(distinct (permno,last_day(delistingdt))) from di")
    zero("select count(*) from dd anti join di using(permno,deldlydt)")
    zero("""select count(*) from dd join di using(permno,deldlydt) where flag is distinct from 'Y'
    or (event_daily is null)<>(delret is null) or abs(event_daily-delret)>0.00000101 or prev_dt<>delistingdt""")
    q("""create or replace temp table ev as select i.* rename(primaryexch as del_exchange),d.* exclude(permno,deldlydt),
    last_day(i.delistingdt) as eom,coalesce(event_daily,delret) as event_return,
    case when raw_rows is null then 'information_only' else 'both' end as event_source,
    p.eom is not null as in_panel from di i left join dd d using(permno,deldlydt)
    left join stock_panel p on i.permno=p.permno and last_day(i.delistingdt)=p.eom""")
    zero("select count(*)-count(distinct (permno,deldlydt)) from ev")
    zero(
        "select count(*) from ev where deldlydt is null or delistingdt is null or permno is null"
    )
    save("delist_events", "select * from ev order by permno,delistingdt")
    q("""create or replace temp table ordinary_check as select e.permno,e.eom,
    coalesce(countif(s.dlycaldt=e.delistingdt),0)>0 as has_final_day,
    countif(s.dlycaldt=e.deldlydt) as overlap,
    coalesce(countif(s.dlycaldt>e.delistingdt and s.dlycaldt<=e.eom),0) as after_final
    from ev e left join days s on s.permno=e.permno and s.dlycaldt between e.delistingdt and greatest(e.eom,e.deldlydt)
    where e.in_panel group by all""")
    zero("select count(*) from ordinary_check where overlap>0")
    save(
        "stock_panel_complete",
        """with joined as (
    select p.*,e.delistingdt,e.deldlydt,e.delret,e.event_daily,e.event_return,e.event_source,e.delretmisstype,
    e.delactiontype,e.delreasontype,e.delpaymenttype,e.delstatustype,c.has_final_day,c.after_final,
    (1+p.compounded)*(1+e.event_return)-1 as with_event,
    case when e.delistingdt is null then p.compounded
    when p.mthdelflg in ('G','M') then p.compounded
    else (1+p.compounded)*(1+e.event_return)-1 end as reconstructed,
    (p.mthcaldt is null and e.event_return is not null and c.has_final_day and c.after_final=0
    and p.nvalid=p.nrows and p.nvalid>0) as can_fill
    from stock_panel p left join ev e using(permno,eom) left join ordinary_check c using(permno,eom))
    select *,abs(mthret-reconstructed) as gap_after,
    case when mthret is not null then mthret when can_fill then with_event end as ret_used,
    case when mthret is not null then 'official' when can_fill then 'daily_plus_event'
    when delistingdt is null then 'missing_no_event' when event_return is null then 'missing_event_return'
    else 'review_daily' end as ret_source from joined""",
    )



def execution_tape(session):
    db, src, save = session
    q = db.execute
    save(
        "tape",
        """select permno,dlycaldt dt,dlyret r,
        coalesce(tradingstatusflg='A' and abs(dlyprc)>0 and dlyvol>0,false) tradeable,false exited
        from days where dlycaldt between '1979-01-01' and '2025-12-31'
        union all select permno,deldlydt,event_return,false,true from delist_events
        where in_panel and deldlydt between '1979-01-01' and '2025-12-31'""",
    )


def prepare(raw, cache):
    cache.mkdir(parents=True, exist_ok=True)
    session = open_session(raw, cache)
    try:
        daily_returns(session)
        monthly_panel(session)
        reconcile_exits(session)
        execution_tape(session)
    finally:
        session[0].close()
