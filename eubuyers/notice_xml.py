"""Reads the winners of one eForms notice from its XML, following the links lot -> tender -> bidder -> company."""
import statistics

from lxml import etree

from .countries import iso2

N = {'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
     'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
     'efac': 'http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1',
     'efbc': 'http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1'}


def first(node, path):
    got = node.xpath(path, namespaces=N)
    return ' '.join(str(got[0] if isinstance(got[0], str) else got[0].text or '').split()) or None if got else None


def every(node, path):
    return [str(x).strip() for x in node.xpath(path + '/text()', namespaces=N)]


def parse(xml):
    """-> one row per winning company: name, national_id, town, country, size, lots, value, currency, bids, joint."""
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    companies = {}
    for c in root.iterfind('.//efac:Organizations/efac:Organization/efac:Company', N):
        companies[first(c, 'cac:PartyIdentification/cbc:ID')] = dict(
            name=first(c, 'cac:PartyName/cbc:Name'), national_id=first(c, 'cac:PartyLegalEntity/cbc:CompanyID'),
            town=first(c, 'cac:PostalAddress/cbc:CityName'),
            country=iso2(first(c, 'cac:PostalAddress/cac:Country/cbc:IdentificationCode')),
            size=first(c, 'efbc:CompanySizeCode'))
    result = root.find('.//efac:NoticeResult', N)
    if result is None:
        return []
    bidders = {first(p, 'cbc:ID'): every(p, 'efac:Tenderer/cbc:ID') for p in result.iterfind('efac:TenderingParty', N)}
    signed = set(every(result, 'efac:SettledContract/efac:LotTender/cbc:ID'))
    bids, picked = {}, set()
    for r in result.iterfind('efac:LotResult', N):
        lot = first(r, 'efac:TenderLot/cbc:ID')
        if first(r, 'cbc:TenderResultCode') == 'selec-w':
            picked |= set(every(r, 'efac:LotTender/cbc:ID'))
        for s in r.iterfind('efac:ReceivedSubmissionsStatistics', N):
            if first(s, 'efbc:StatisticsCode') == 'tenders':
                try:
                    bids[lot] = float(first(s, 'efbc:StatisticsNumeric'))
                except (TypeError, ValueError):
                    pass
    winning = (signed & picked) or picked or signed
    out = {}
    for t in result.iterfind('efac:LotTender', N):
        if first(t, 'cbc:ID') not in winning:
            continue
        lot = first(t, 'efac:TenderLot/cbc:ID')
        amount = t.find('cac:LegalMonetaryTotal/cbc:PayableAmount', N)
        members = bidders.get(first(t, 'efac:TenderingParty/cbc:ID'), [])
        for org in members:
            c = companies.get(org)
            if not c or not c['name']:
                continue
            w = out.setdefault(c['name'], dict(c, lots=[], value=None, currency=None, bids=[], joint=False))
            w['joint'] |= len(members) > 1
            if lot and lot not in w['lots']:
                w['lots'].append(lot)
                if lot in bids:
                    w['bids'].append(bids[lot])
            if amount is not None and amount.text:
                w['value'] = (w['value'] or 0) + float(amount.text)
                w['currency'] = amount.get('currencyID')
    for w in out.values():
        w['bids'] = statistics.median(w['bids']) if w['bids'] else None
    return list(out.values())
