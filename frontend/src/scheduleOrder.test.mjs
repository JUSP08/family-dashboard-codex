import test from 'node:test';
import assert from 'node:assert/strict';
import {compareScheduleEvents, deduplicateCalendarEvents} from './calendarDisplay.js';
import {eventOccursOnDate} from './calendarDates.js';

const rawDate = new Date(2026,11,16);
const timed = (title,clock) => ({title,rawDate:new Date('2026-12-16T'+clock+':00-05:00'),startInstant:'2026-12-16T'+clock+':00-05:00'});
const custom = (title,data) => ({title,rawDate,isCustom:true,rawCustomData:data});
const all = {title:'School spirit',rawDate,allDayStart:'2026-12-16',allDayEnd:'2026-12-18',time:'All Day'};
test('order per day after merging calendars and custom entries',()=>{
  const events=deduplicateCalendarEvents([all,custom('Optional: Craft',{time:'13:00'}),timed('Dinner','18:30'),
    {...all,title:'Optional: Shop'},custom('Practice',{startTime:'15:25'}),timed('Midnight','00:00'),
    custom('Reading',{time:'08:30'}),timed('Trip (optional)','07:00'),timed('Lunch','12:00'),
    custom('No clock', {time:null}),timed('Meeting','08:30')].map((x,id)=>({...x,id})));
  const day=n=>events.filter(e=>eventOccursOnDate(e,new Date(2026,11,n))).sort(compareScheduleEvents).map(e=>e.title);
  assert.deepEqual(day(16),['Midnight','Reading','Meeting','Lunch','Practice','Dinner','School spirit','No clock','Trip (optional)','Optional: Craft','Optional: Shop']);
  assert.deepEqual(day(17),['School spirit','Optional: Shop']);
  assert.deepEqual(day(18),[]);
});
