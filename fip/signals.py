"""Stock universe, sequential sorts and six-month cohort returns."""

import duckdb


def open_session(cache, dest):
    db = duckdb.connect(
        config={"threads": 4, "memory_limit": "3GB", "preserve_insertion_order": False}
    )
    q = db.execute
    q("set enable_progress_bar=false")
    for name in ["annual_links", "stock_panel_complete"]:
        db.read_parquet(str(cache / (name + ".parquet"))).create_view(name)

    def write(name, sql):
        print("Building", name, flush=True)
        db.sql(sql).write_parquet(str(cache / (name + ".parquet")), compression="zstd")

    q("create view panel as select *,year(eom)*12+month(eom) mi from stock_panel_complete")
    return db, write, dest


def eligible_signals(session):
    db, write, dest = session
    q = db.execute
    # Eligibility is measured at the end of the skipped month.
    q("""create temp table sig as select *,sign(pret)*(neg-pos)/n as id from (
    with accounting as (
      select permno,july_from,datadate,be_proxy from annual_links
      where link_count=1 and permno is not null and datafmt='STD' and consol='C'
      qualify row_number() over(partition by permno,july_from order by datadate desc,
          (indfmt='INDL') desc,gvkey,be_proxy nulls last)=1
    ), roll as (
      select permno,eom as skip_end,mi,common_close,price5_close,abs(mthprc) as price,
        mthdelflg,delistingdt,
        count(compounded) over w as nmonths,
        count(delistingdt) over w as prior_exit,
        product(1+compounded) over w-1 as pret,
        sum(nvalid) over w as n,sum(npos) over w as pos,sum(nneg) over w as neg,
        sum(nzero) over w as zeros,sum(nrows-nvalid) over w as missing_days
      from panel window w as (partition by permno order by mi range between 12 preceding and 1 preceding)
    ), joined as (
      select r.*,a.datadate,a.be_proxy,a.july_from,
        last_day(skip_end+interval 1 month) as hold_start_month,
        last_day(skip_end-interval 1 month) as formation_end,
        date_trunc('month',skip_end-interval 12 month)::date as formation_start
      from roll r left join accounting a on r.permno=a.permno and
      a.july_from=make_date(year(skip_end+interval 1 day)-if(month(skip_end+interval 1 day)<7,1,0),7,1)
      where skip_end>=date '1927-01-31'
    ) select *,case when not common_close or delistingdt is not null or mthdelflg is distinct from 'N' then 'inactive_or_not_common'
      when not coalesce(price5_close,false) then 'price'
      when be_proxy<0 then 'negative_BE'
      when nmonths<>12 or prior_exit>0 or n<=0 then 'history'
      else 'eligible' end as status
    from joined) where status='eligible' """)
    db.sql("""select skip_end,count(*) as eligible from sig where skip_end between
       '1979-12-31' and '2025-11-30' group by 1 order by 1""").df().to_csv(
        dest / "universe.csv", index=False
    )


def historical_sorts(session):
    db, write, dest = session
    q = db.execute
    # Future returns enter only after membership is fixed.
    q("""create temp table members as with winners as (
      select skip_end,permno,id,ntile(5) over(partition by skip_end order by pret desc,permno) pret_q
      from sig where skip_end<='2007-06-30')
      select *,ntile(5) over(partition by skip_end,pret_q order by id desc,permno) id_q from winners""")
    q("""create temp table outcomes as with a as (
      select permno,eom as skip_end,mi,
        min(case when delistingdt is not null then mi end) over w as exit_mi,
        min(case when delistingdt is not null and (event_return is null or mthdelflg='G' or gap_after>0.0001) then mi end) over w as uncertain_exit,
        max(mi) over() as last_mi
      from panel window w as (partition by permno order by mi range between 1 following and 6 following)
    ), b as (select a.*,coalesce(exit_mi,mi+6) as end_mi from a semi join members using(permno,skip_end)),
    r as (select b.permno,b.skip_end,b.mi,b.end_mi,b.exit_mi,b.uncertain_exit,b.last_mi,
        count(p.ret_used) as known,product(1+p.ret_used)-1 as wealth
      from b left join panel p on b.permno=p.permno and p.mi between b.mi+1 and b.end_mi
      group by all)
    select permno,skip_end,exit_mi is not null as exited,mi+6<=last_mi as mature,
      case when mi+6>last_mi then 'pending'
           when uncertain_exit=exit_mi then 'uncertain_exit'
           when known<>end_mi-mi then 'missing'
           else 'ok' end as outcome,
      case when outcome='ok' then wealth end as ret6 from r""")
    db.sql("""select skip_end,id_q,pret_q,avg(ret6) as ret6
        from members join outcomes using(permno,skip_end)
        group by all order by 1,2,3""").df().to_csv(dest / "cohorts.csv", index=False)


def trading_sorts(session):
    db, write, dest = session
    q = db.execute
    # Keep the same eligibility requirement for the shorter formation period.
    q("""create or replace temp table signal11 as with m as (
    select permno,eom as skip_end,product(1+compounded) over w-1 pret,
    sum(nneg-npos) over w / sum(nvalid) over w as ratio
    from panel where eom>='1977-12-31'
    window w as (partition by permno order by year(eom)*12+month(eom) range between 11 preceding and 1 preceding))
    select s.permno,s.skip_end,last_day(s.skip_end-interval 1 month) formation_end,m.pret,sign(m.pret)*ratio id
    from sig s join m using(permno,skip_end)""")
    rank = """with z as (
    select s.permno,s.skip_end,s.formation_end,s.pret,s.id,p.mthcap,p.primaryexch,
    quantile_cont(p.mthcap,[0.2,0.5]) filter(p.primaryexch='N' and p.mthcap>0) over(partition by s.skip_end) as bp
    from sig s join panel p
    on s.permno=p.permno and s.skip_end=p.eom where s.skip_end between '1978-12-31' and '2025-11-30'),
    b as (select *,unnest(case when mthcap>=bp[2] then [0,1,2] when mthcap>=bp[1] then [0,1] else [0] end) as pool from z),
    w as (select *,ntile(5) over(partition by skip_end,pool order by pret desc,permno) as p from b)
    select permno,skip_end,formation_end,pret,id,mthcap,bp[1] as p20,bp[2] as p50,pool,p,
    ntile(5) over(partition by skip_end,pool,p order by id desc,permno) as g from w where p in (1,5)"""
    short_rank = rank.replace("from sig s", "from signal11 s")
    assert short_rank != rank
    write(
        "sel",
        f"""select *,12 as lookback from ({rank})
      union all select *,11 as lookback from ({short_rank}) where pool=0""",
    )
    write("caps", "select permno,eom,mthcap from panel where eom>='1978-12-31'")


def construct(cache, dest):
    session = open_session(cache, dest)
    try:
        eligible_signals(session)
        historical_sorts(session)
        trading_sorts(session)
    finally:
        session[0].close()
