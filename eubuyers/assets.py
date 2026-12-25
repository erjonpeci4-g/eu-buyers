"""The pipeline as Dagster assets: what depends on what, daily partitions, checks that stop bad data, a daily schedule.

    dagster dev -m eubuyers.assets          the web view
    python pipeline.py                      everything in one go, without the web view
"""
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from . import clean, export
from .fetch import reference, ted_api, ted_csv, ted_xml
from .match import build
from .paths import HERE, LAKE

os.environ.setdefault('EUBUYERS_LAKE', LAKE.as_posix())
dbt = DbtProject(project_dir=HERE / 'dbt', profiles_dir=HERE / 'dbt')
DBT = str(Path(sys.executable).with_name('dbt.exe' if sys.platform == 'win32' else 'dbt'))
if not dbt.manifest_path.exists():  # first use: dbt lists its models, so Dagster can show them
    subprocess.run([DBT, 'parse', '--project-dir', str(HERE / 'dbt'), '--profiles-dir', str(HERE / 'dbt')], check=True)
days = dg.DailyPartitionsDefinition(start_date='2023-10-02', end_offset=1)  # first eForms with winners
years = dg.StaticPartitionsDefinition([str(y) for y in range(2018, 2024)])


@dg.asset(partitions_def=years, group_name='raw')
def raw_ted_csv(context):
    """Award notices 2018-2023 in the old format, one zip a year."""
    context.log.info('new' if ted_csv.fetch(int(context.partition_key)) else 'already here')


@dg.asset(partitions_def=days, group_name='raw', backfill_policy=dg.BackfillPolicy.single_run())
def raw_ted_results(context):
    """Award notices in the eForms format, one file per publication day. A failed day does not stop the others."""
    keys = [dt.date.fromisoformat(k) for k in context.partition_keys]
    new, failed = ted_api.fetch_range('results', min(keys), max(keys), log=context.log.info)
    if failed:
        raise dg.Failure(f'{len(failed)} days failed, run them again: {failed}', metadata={'new': new})
    return dg.MaterializeResult(metadata={'new_notices': new})


@dg.asset(group_name='raw')
def raw_ted_open(context):
    """A snapshot of every tender that can still be answered today."""
    n = ted_api.fetch_day('open', dt.date.today())
    context.log.info('already here' if n is None else f'{n} notices')


@dg.asset(group_name='raw')
def raw_reference(context):
    """Exchange rates of the European Central Bank and the official names of what can be bought (CPV)."""
    reference.rates(), reference.cpv()


@dg.asset(deps=[dg.AssetDep(raw_ted_results, partition_mapping=dg.AllPartitionMapping())], group_name='raw')
def raw_ted_xml(context):
    """Full notices, only where the flat lists cannot tell the winners apart."""
    failed = [n for y in range(2023, dt.date.today().year + 1) for n in ted_xml.fetch_year(y, log=context.log.info)[1]]
    return dg.MaterializeResult(metadata={'failed': len(failed)})


@dg.asset(deps=[dg.AssetDep(raw_ted_csv, partition_mapping=dg.AllPartitionMapping()), raw_ted_open, raw_reference, raw_ted_xml],
          group_name='clean')
def clean_tables(context):
    """Both formats in the same three tables. Only new or changed days are redone."""
    clean.run(log=context.log.info)


@dg.asset(deps=[clean_tables], group_name='match')
def matched_buyers(context):
    """Different spellings of one buyer, joined."""
    build.run('buyers', context.log.info)


@dg.asset(deps=[clean_tables, matched_buyers], group_name='match')
def matched_winners(context):
    """Different spellings of one winner, joined."""
    build.run('wins', context.log.info)


@dbt_assets(manifest=dbt.manifest_path)
def dbt_models(context: dg.AssetExecutionContext, dbt_cli: DbtCliResource):
    """`dbt build` runs each model and its tests together: a failed test stops everything after it."""
    yield from dbt_cli.cli(['build'], context=context).stream()


@dg.asset(deps=[dbt_models], group_name='publish')
def app_data(context):
    """The small files the app opens. Written only when every test above passed."""
    context.log.info(json.dumps(export.run()))


daily = dg.define_asset_job('daily', dg.AssetSelection.all() - dg.AssetSelection.assets(raw_ted_csv, raw_ted_results))
defs = dg.Definitions(
    assets=[raw_ted_csv, raw_ted_results, raw_ted_open, raw_reference, raw_ted_xml, clean_tables, matched_buyers, matched_winners,
            dbt_models, app_data],
    jobs=[daily], schedules=[dg.build_schedule_from_partitioned_job(
        dg.define_asset_job('fetch_yesterday', [raw_ted_results], partitions_def=days), hour_of_day=9),
        dg.ScheduleDefinition(job=daily, cron_schedule='30 9 * * 1-5')],
    resources={'dbt_cli': DbtCliResource(project_dir=dbt, dbt_executable=DBT)})
