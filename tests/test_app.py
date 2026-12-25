"""The app on its real data file: every page answers, and the totals add up to the rows behind them."""
import pytest

import app


@pytest.fixture(scope='module', autouse=True)
def store():
    app.S = app.Store()


@pytest.mark.parametrize('stem', ['7953', '331', '48', '45', '9091'])
def test_list_and_record_agree(stem):
    x = app.buyers({'stem': stem, 'from': 'XK'})
    assert x['rows'] and x['all']['abroad'] <= x['all']['tenders']
    top = x['rows'][0]
    one = app.buyer({'id': str(top['buyer']), 'stem': stem})
    assert (one['sum']['n'], one['sum']['f']) == (top['n'], top['f'])
    assert len({w['notice_id'] for w in one['abroad']}) == one['sum']['f'] or one['sum']['f'] > 100
    assert all(w['url'].startswith('https://ted.europa.eu/') for w in one['abroad'])
    assert sum(top['strip']) <= top['f']


def test_every_example_scores_high():
    for stem in ('48', '7934', '331'):
        rows = app.buyers({'stem': stem, 'from': 'XK'})['rows']
        assert len(rows) >= 20 and sum(b['f'] for b in rows[:10]) > 0.6 * sum(b['n'] for b in rows[:10])


def test_no_eu_bodies_unless_asked():
    assert not any(b['eu_body'] for b in app.buyers({'stem': '7953', 'from': 'XK'})['rows'])


def test_country_filter_keeps_the_choice_of_countries():
    one, every = app.buyers({'stem': '7953', 'from': 'XK', 'in': 'DE'}), app.buyers({'stem': '7953', 'from': 'XK'})
    assert {b['country'] for b in one['rows']} == {'DE'} and one['places'] == every['places']


@pytest.mark.parametrize('q, stem', [('cleaning', '9091'), ('translation', '7953'), ('furniture', '39'), ('web design', '72413'), ('software', '48')])
def test_search_in_plain_words(q, stem):
    assert app.S.lines_like(q)[0]['stem'] == stem


def test_open_find_and_wrong_questions():
    assert app.open_now({'stem': '48'})['rows']
    assert any('Trafikverket' in b['name'] for b in app.find({'q': 'trafikverket'}))
    assert app.find({'q': '%'}) == [] and app.S.lines_like("'; drop table") == []
    with pytest.raises(KeyError):
        app.buyers({'stem': '99x'})


def test_kosovo_winners_are_from_kosovo():
    names = {r['company_name'] for r in app.won({'from': 'XK'})['rows']}
    assert names and not any(w in ' '.join(filter(None, names)) for w in ('Istanbul', 'Shandong', 'Elbit', 'Sanmar'))
