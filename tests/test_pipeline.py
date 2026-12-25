"""The pipeline on a tiny lake in a temporary folder, with TED replaced by a fake. No network. Run: python -m pytest -q"""
import datetime as dt
import gzip
import json

import polars as pl
import pytest

from eubuyers import clean, net
from eubuyers.countries import iso2
from eubuyers.fetch import ted_api, ted_xml
from eubuyers.match import build, evaluate, names
from eubuyers.notice_xml import parse

DAY = dt.date(2025, 3, 3)  # a Monday


def notice(n, winners=('Alfa GmbH',), countries=('AUT',), **more):
    return {'publication-number': f'{n}-2025', 'publication-date': '2025-03-03+01:00', 'notice-type': 'can-standard',
            'procedure-identifier': f'p{n}', 'buyer-name': {'deu': ['Stadt Bonn']}, 'buyer-country': ['DEU'], 'buyer-city': {'deu': ['Bonn']},
            'classification-cpv': ['79530000'], 'winner-name': {'deu': list(winners)}, 'winner-country': list(countries),
            'winner-selection-status': ['selec-w'], 'tender-value': ['1000'], 'tender-value-cur': ['EUR'], **more}


@pytest.fixture
def lake(tmp_path, monkeypatch):
    for m in (ted_api, ted_xml, clean):
        monkeypatch.setattr(m, 'RAW', tmp_path / 'raw')
    monkeypatch.setattr(clean, 'CLEAN', tmp_path / 'clean')
    return tmp_path


def fake_ted(monkeypatch, notices, total=None, asked=None):
    def get(url, body=None, **_):
        if asked is not None:
            asked.append(body['query'])
        return json.dumps({'notices': notices, 'totalNoticeCount': len(notices) if total is None else total}).encode()
    monkeypatch.setattr(net, 'get', get)


def test_second_run_asks_for_nothing(lake, monkeypatch):
    asked = []
    fake_ted(monkeypatch, [notice(1)], asked=asked)
    assert ted_api.fetch_range('results', DAY, DAY, log=str) == (1, [])
    assert ted_api.fetch_range('results', DAY, DAY, log=str) == (0, [])
    assert len(asked) == 1


def test_incomplete_day_is_not_saved_and_can_be_refilled(lake, monkeypatch):
    fake_ted(monkeypatch, [notice(1)], total=2)  # TED says 2, sends 1
    assert ted_api.fetch_range('results', DAY, DAY, log=str) == (0, [DAY])
    assert not ted_api.file_for('results', DAY).exists()
    fake_ted(monkeypatch, [notice(1), notice(2)])
    assert ted_api.fetch_range('results', DAY, DAY, log=str) == (2, [])


def test_one_failed_day_does_not_stop_the_others(lake, monkeypatch):
    def get(url, body=None, **_):
        if '20250304' in body['query']:
            raise net.SourceDown('no answer')
        return json.dumps({'notices': [notice(1)], 'totalNoticeCount': 1}).encode()
    monkeypatch.setattr(net, 'get', get)
    assert ted_api.fetch_range('results', DAY, DAY + dt.timedelta(2), log=str) == (2, [DAY + dt.timedelta(1)])


def test_refill_replaces_the_day(lake, monkeypatch):
    fake_ted(monkeypatch, [notice(1)])
    ted_api.fetch_day('results', DAY)
    fake_ted(monkeypatch, [notice(1), notice(2), notice(3)])
    assert ted_api.fetch_day('results', DAY) is None
    assert ted_api.fetch_day('results', DAY, again=True) == 3


def test_cleaning_twice_gives_the_same_rows(lake, monkeypatch):
    fake_ted(monkeypatch, [notice(1), notice(1), notice(2, ('A Ltd', 'B Ltd'), ('IRL', 'IRL'))])
    ted_api.fetch_day('results', DAY)
    path = ted_api.file_for('results', DAY)
    assert clean.clean_day(path) == 2  # the repeated notice counts once
    one = pl.read_parquet(lake / 'clean/wins/2025-03-03.parquet')
    clean.clean_day(path)
    assert one.equals(pl.read_parquet(lake / 'clean/wins/2025-03-03.parquet'))
    assert len(one) == 3 and not clean.newer(path, '2025-03-03')


def test_who_won_is_only_claimed_when_the_lists_line_up():
    one = clean.from_eforms(notice(1))[2]
    assert [(w['country'], w['linked'], w['value']) for w in one] == [('AT', 'single', 1000.0)]
    two = clean.from_eforms(notice(2, ('A Ltd', 'B Ltd'), ('DEU', 'AUT')))[2]
    assert [(w['name'], w['country'], w['linked'], w['value']) for w in two] == [('A Ltd', 'DE', 'lists', None), ('B Ltd', 'AT', 'lists', None)]
    odd = clean.from_eforms(notice(3, ('A Ltd', 'B Ltd', 'C Ltd'), ('DEU', 'AUT')))[2]
    assert {(w['country'], w['linked']) for w in odd} == {(None, 'unclear')}


def test_countries():
    assert [iso2(x) for x in ('DEU', 'XKX', '1A', 'KS', 'UK', 'EL', 'GRC')] == ['DE', 'XK', 'XK', 'XK', 'GB', 'GR', 'GR']


@pytest.mark.parametrize('a, b', [
    ('PHU Anmar Sp. z o.o. Sp. k.', 'P.H.U. ANMAR Spółka z o. o. Sp. K.'), ('Gomec Srl', 'GOMEC S.R.L.'),
    ('Land Hessen, vertreten durch das HCC', 'Land Hessen'), ('Müller & Söhne GmbH', 'MÜLLER UND SÖHNE G.m.b.H.')])
def test_spellings_with_the_same_core(a, b):
    assert names.split_name(a)[0] == names.split_name(b)[0]


def test_company_numbers():
    assert names.number('FR 40 303 265 045', 'FR') == names.number('303 265 045 00012', 'FR')
    assert names.number('Romania', 'RO') == names.number('0', 'RO') == names.number('00000000', 'RO') == ''


def test_groups_with_other_numbers_stay_apart():
    g = build.Groups(['111222333', '444555666', ''], ['alfa bau', 'alfa bau', 'alfa bau'], 60)
    assert g.join(0, 2) and not g.join(0, 1)


def test_rates():
    p, r, _ = evaluate.rates([True, True, False, False], [True, False, True, False], [1, 1, 1, 1])
    assert (p, r) == (0.5, 0.5)


def test_xml_follows_lot_to_bidder_to_company():
    ns = ' '.join(f'xmlns:{k}="{v}"' for k, v in __import__('eubuyers.notice_xml', fromlist=['N']).N.items())
    org = lambda i, n, c: (f'<efac:Organization><efac:Company><cac:PartyIdentification><cbc:ID>{i}</cbc:ID></cac:PartyIdentification><cac:PartyName>'
                           f'<cbc:Name>{n}</cbc:Name></cac:PartyName><cac:PostalAddress><cac:Country><cbc:IdentificationCode>{c}'
                           f'</cbc:IdentificationCode></cac:Country></cac:PostalAddress></efac:Company></efac:Organization>')
    lot = lambda i: (f'<efac:LotResult><cbc:TenderResultCode>selec-w</cbc:TenderResultCode><efac:LotTender><cbc:ID>TEN-{i}</cbc:ID></efac:LotTender>'
                     f'<efac:TenderLot><cbc:ID>LOT-{i}</cbc:ID></efac:TenderLot></efac:LotResult>')
    ten = lambda i, v: (f'<efac:LotTender><cbc:ID>TEN-{i}</cbc:ID><cac:LegalMonetaryTotal><cbc:PayableAmount currencyID="EUR">{v}</cbc:PayableAmount>'
                        f'</cac:LegalMonetaryTotal><efac:TenderingParty><cbc:ID>TPA-{i}</cbc:ID></efac:TenderingParty><efac:TenderLot><cbc:ID>LOT-{i}'
                        f'</cbc:ID></efac:TenderLot></efac:LotTender>')
    tpa = lambda i, o: f'<efac:TenderingParty><cbc:ID>TPA-{i}</cbc:ID><efac:Tenderer><cbc:ID>{o}</cbc:ID></efac:Tenderer></efac:TenderingParty>'
    xml = (f'<x {ns}><efac:NoticeResult>{lot(1)}{lot(2)}{ten(1, 50)}{ten(2, 70)}{tpa(1, "O1")}{tpa(2, "O2")}</efac:NoticeResult>'
           f'<efac:Organizations>{org("O2", "Heim AG", "DEU")}{org("O1", "Kos Sh.p.k.", "XKX")}{org("O3", "Not a winner", "FRA")}</efac:Organizations></x>')
    got = {r['name']: (r['country'], r['value'], r['lots']) for r in parse(xml.encode())}
    assert got == {'Kos Sh.p.k.': ('XK', 50.0, ['LOT-1']), 'Heim AG': ('DE', 70.0, ['LOT-2'])}


def test_private_people_are_not_named():
    import duckdb
    from eubuyers.export import people
    db = duckdb.connect()
    db.execute("create table p_wins_abroad (company_name varchar)")
    persons = ['Anna Example', 'Dr. Jan Example', 'Eva Maria Example', 'Max Example, MBA, Einzelunternehmer']
    firms = ['Example Consulting', 'Example GmbH', 'EDISOFT', 'University of Example']
    db.executemany('insert into p_wins_abroad values (?)', [[n] for n in persons + firms])
    assert people(db) == sorted(persons)
