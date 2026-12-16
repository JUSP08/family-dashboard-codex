from unittest import TestCase
from unittest.mock import patch
from datetime import datetime, timedelta
from services import bethel_hourly as w

class HourlyTests(TestCase):
    def setUp(self):
        self.now=datetime(2026,12,15,22,tzinfo=w.LOCAL)
        self.day=self.now.date()+timedelta(days=1)
        self.data=dict(updateTime=self.now.isoformat(),periods=[])
    def add(self,h,temp,condition,prob=None,wind='8 mph'):
        self.data['periods'].append(dict(startTime=datetime(2026,12,16,h,tzinfo=w.LOCAL).astimezone(w.timezone.utc).isoformat(),temperature=temp,temperatureUnit='F',shortForecast=condition,probabilityOfPrecipitation={'value':prob},windSpeed=wind))
    def result(self):
        return w.render(self.data,self.day,self.now)
    def test_school_hours(self):
        self.add(1,52,'Snow',80)
        self.add(8,40,'Chance Rain Showers',49)
        self.add(10,43,'Rain Showers',77)
        self.add(15,39,'Chance Rain Showers',30,'21 mph')
        self.add(19,34,'Mostly Clear',2)
        s=self.result()['summary']
        for t in ['8 AM','49 percent','10 AM','77 percent','3 PM','21 miles','7 PM','34 degrees']:self.assertIn(t,s)
        self.assertNotIn('52',s)
        self.assertNotIn('snow',s)
    def test_partial(self):
        self.add(15,36,'Snow')
        self.assertNotIn('percent',self.result()['summary'])
        self.assertNotIn('8 AM',self.result()['summary'])
    def test_missing(self):
        self.add(8,None,'Rain')
        with self.assertRaises(ValueError):self.result()
    def test_old(self):
        self.add(8,32,'Snow')
        self.data['updateTime']=(self.now-timedelta(days=2)).isoformat()
        with self.assertRaises(ValueError):self.result()
    def test_no_network(self):
        with patch.object(w,'fetch',side_effect=w.requests.Timeout):
            self.assertFalse(w.weather_for(self.day)['available'])
    def test_grid_fallback(self):
        self.add(8,40,'Sunny')
        with patch.object(w,'fetch',side_effect=[w.requests.Timeout,self.data]) as fetch,patch.object(w,'datetime',wraps=datetime) as clock:
            clock.now.return_value=self.now
            self.assertTrue(w.weather_for(self.day)['available'])
            self.assertEqual(fetch.call_args.args[0],w.GRID)

    def test_kids_rain_and_wind(self):
        self.add(1,52,'Snow',80)
        self.add(8,40,'Chance Rain Showers',49)
        self.add(10,43,'Rain Showers',77)
        self.add(15,39,'Chance Rain Showers',30,'21 mph')
        self.add(19,34,'Mostly Clear',2)
        s=self.result()['spoken']
        for word in ['chilly','rain showers','windy','raincoat','tonight']: self.assertIn(word,s)
        self.assertNotRegex(s, r'[0-9%]|percent|snow')
    def test_summer(self):
        self.add(8,76,'Sunny')
        self.add(15,88,'Sunny')
        self.assertIn('light clothes', self.result()['spoken'])
    def test_cold(self):
        self.add(8,23,'Snow Showers')
        self.assertIn('gloves', self.result()['spoken'])
        self.assertIn('boots', self.result()['spoken'])
    def test_no_imagined_morning(self):
        self.add(15,54,'Mostly Cloudy')
        self.assertNotRegex(self.result()['spoken'],'morning|rain|windy')
