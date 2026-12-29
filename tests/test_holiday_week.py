import copy
import datetime as dt
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import seed_builder as parser
import sync

class HolidayWeekTests(unittest.TestCase):
    def setUp(self):
        self.week = dt.date(2026,12,28)
        dates = [(self.week+dt.timedelta(days=i)).strftime('%d.%m.%y') for i in range(4)]
        self.data = {'dates': dates, 'sheet_dates': [list(map(list,zip(parser.DAYS[:4],dates))) for _ in range(2)],
            'groups': {'TEST-26-1':{'days':{day:[] for day in parser.DAYS}}}}
        self.data['groups']['TEST-26-1']['days']['Понедельник'] = [
            {'date': dates[0], 'subject': 'Test', 'time':'08:10–09:40'}]
    def test_confirmed_holiday_prefix_is_valid(self):
        sync.validate_schedule(self.data,self.week)
        sync.validate_schedule(json.loads(json.dumps(self.data)),self.week)
    def test_unknown_short_week_is_not_accepted(self):
        with self.assertRaises(ValueError):sync.validate_schedule(self.data, self.week-dt.timedelta(days=7))
    def test_malformed_date_evidence_rejected(self):
        for mutate in [lambda x:x['dates'].pop(1),lambda x:x['sheet_dates'][0].pop(),
        lambda x:x['sheet_dates'][0][0].__setitem__(0,'Вторник'),lambda x:x.pop('sheet_dates'),
        lambda x:x['sheet_dates'][0].append(x['sheet_dates'][0][0]),lambda x:x['dates'].pop()]:
            with self.subTest(mutate=mutate):
                bad=copy.deepcopy(self.data);mutate(bad)
                with self.assertRaises(ValueError):sync.validate_schedule(bad,self.week)
    def test_outside_range_and_empty_rejected(self):
        bad=copy.deepcopy(self.data)
        bad['groups']['TEST-26-1']['days']['Пятница']=[{'date':'01.01.27','subject':'Test','time':'08:10–09:40'}]
        with self.assertRaises(ValueError):sync.validate_schedule(bad,self.week)
        bad=copy.deepcopy(self.data);bad['groups']={}
        with self.assertRaises(ValueError):sync.validate_schedule(bad,self.week)
    def test_holiday_monday_and_midweek(self):
        for offsets in ([1,2,3,4,5],[0,1,3,4,5]):
            with self.subTest(offsets=offsets):
                modified=copy.deepcopy(self.data)
                dates=[(self.week+dt.timedelta(days=i)).strftime('%d.%m.%y') for i in offsets]
                modified['dates']=dates
                modified['sheet_dates']=[[[parser.DAYS[i],d] for i,d in zip(offsets,dates)] for _ in range(2)]
                for day in parser.DAYS:
                    modified['groups']['TEST-26-1']['days'][day]=[]
                modified['groups']['TEST-26-1']['days'][parser.DAYS[offsets[0]]]=[
                    {'date': dates[0], 'subject': 'Test', 'time':'08:10–09:40'}]
                with patch.dict(sync.VERIFIED_SHORT_WEEKS,{self.week:offsets}):
                    sync.validate_schedule(modified,self.week)
                    self.assertEqual(sync.this_monday(dt.datetime.strptime(dates[0],'%d.%m.%y').date()),self.week)
    def test_folder_date_without_range(self):
        self.assertEqual(sync.folder_start('28.12',self.week),self.week)
        self.assertEqual(sync.folder_start('21.12-26.12',self.week),self.week-dt.timedelta(days=7))
