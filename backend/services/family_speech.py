"""Speech-only formatting. Do not edit source calendars or generate new commitments."""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
CONCERT = re.compile(r"^(?:BHS|Bethel High School) winter concert(?:\s+\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?)?$",re.I)
def clock(event):
    try:
        return datetime.fromisoformat(event["start"].replace("Z","+00:00")).astimezone(EASTERN)
    except (ValueError,KeyError,AttributeError,TypeError):
        return None

def unique_events(events):
    seen=set()
    for row in events:
        e=dict(row)
        start=clock(e)
        if start and not e.get('cancelled') and CONCERT.fullmatch(e['title'].strip()):
            if start in seen:
                continue
            seen.add(start)
            e['title']='Bethel High School Winter Concert'
        yield e

def spoken_date(d):
    suffix='th' if 11<=d.day<=13 else {1:'st',2:'nd',3:'rd'}.get(d.day%10,'th')
    return f"{d:%A}, {d:%B} {d.day}{suffix}"

def natural(text):
    def convert(match):
        try:return spoken_date(date.fromisoformat(match[0]))
        except ValueError:return match[0]
    return re.sub(r'\b\d{4}-\d\d-\d\d\b',convert,text).replace(' @ ',' at ').strip().rstrip('.')

def children(profile,school=None,activity=None):
    return [p['name'] for p in (profile or {}).get('children',[]) if p.get('name')
            and (not school or p.get('school')==school)
            and (not activity or activity in p.get('confirmed_activities',[]))]

def name_for(row,profile,school=None,activity=None):
    members=children(profile,school,activity)
    if row.get('children'):
        members=[n for n in members if n in row['children']]
    return members[0] if len(members)==1 and (row.get('children') or school or activity) else ''

def say_event(e,profile):
    title=natural(e['title'])
    start=clock(e)
    at=start.strftime('%I:%M %p').lstrip('0').replace(':00 ',' ') if start else None
    if e.get('cancelled') or re.match(r'cancel+ed\b',title,re.I):
        return ('' if re.match(r'cancel+ed\b',title,re.I) else 'Canceled: ')+title+(f' at {at}.' if at else '.')
    if title=='PTO Event: Holiday Shop' and 'JES Calendar' in e.get('sources',[]):
        return 'The holiday shop is open at Johnson School today!'
    if e.get('all_day'):
        if title.startswith('BMS Math 6/7: '):
            who=[c['name'] for c in (profile or {}).get('children',[]) if str(c.get('grade')) in ('6','7') and c.get('school')=='Bethel Middle School']
            if len(who)==1:
                item=dict(e,children=who,text=title,date=date.today().isoformat())
                if title in ('BMS Math 6/7: Unit 3 review worksheet due at start of class','BMS Math 6/7: Dividing fractions assessment'):
                    return say_item(item,date.today(),profile)
        return title+'.'
    if not at:return title+'.'
    if title=='BHS Wrestling practice':
        who=name_for(e,profile,'Bethel High School','wrestling')
        if who:return f"{who}, you've got wrestling practice at {at}."
    if title.endswith(' at Danceline') and title[:-13] in children(profile,activity='dance'):
        return f'{title[:-13]}, dance at Danceline starts at {at}.'
    if title=='Bethel High School Winter Concert':
        venue=' in the high school auditorium' if start.date()==date(2026,12,16) else ''
        intro="And tonight, the" if start.hour>=18 else "The"
        return f'{intro} Bethel High School winter concert starts at {at}{venue}.'
    return f'At {at}, {title}.'

HIGH_DRILL = 'BHS morning bus drill, weather permitting: wear appropriate clothing and shoes'
JOHNSON_DRILL = 'Johnson School: Wear closed-toe, flat non-slip shoes and pants for the bus drill'

def say_notices(rows,day,profile):
    lines=[say_item(row,day,profile) for row in rows]
    pairs={}
    for index,row in enumerate(rows):
        title=row.get('title') or row.get('text')
        if title in (HIGH_DRILL,JOHNSON_DRILL) and row.get('date') and not row.get('cancelled'):
            pairs.setdefault(row['date'],{}).setdefault(title,[]).append(index)
    for stamp,group in pairs.items():
        if any(len(group.get(t,[]))!=1 for t in (HIGH_DRILL,JOHNSON_DRILL)):
            continue
        i,j=group[HIGH_DRILL][0],group[JOHNSON_DRILL][0]
        high=name_for(rows[i],profile,'Bethel High School')
        elem=name_for(rows[j],profile,'Johnson Elementary')
        if not high or not elem or high==elem:
            continue
        when=date.fromisoformat(stamp)
        label='today' if when==day else 'tomorrow' if when==day+timedelta(days=1) else 'on '+spoken_date(when)
        lines[min(i,j)]=(f"{high} and {elem}, you both have bus drills scheduled for {label}. "
                         "Wear comfortable pants and closed-toe shoes with flat, non-slip soles. "
                         f"{high}, yours is in the morning if the weather cooperates.")
        lines[max(i,j)]=None
    return [line for line in lines if line is not None]

def say_item(row,day,profile):
    t=row.get('title') or row['text']
    when=date.fromisoformat(row.get('date',day.isoformat()))
    label='today' if when==day else 'tomorrow' if when==day+timedelta(days=1) else 'on '+spoken_date(when)
    if t==HIGH_DRILL:
        who=name_for(row,profile,'Bethel High School')
        return (who+', ' if who else '')+f'the high school bus drill is scheduled for {label} morning, weather permitting. If you ride the bus, wear sneakers and comfortable pants.'
    if t==JOHNSON_DRILL:
        who=name_for(row,profile,'Johnson Elementary')
        return (who+', ' if who else '')+f'for the Johnson School bus drill {label}, wear closed-toe shoes with flat, non-slip soles and comfortable pants.'
    if t=='BMS Math 6/7: Unit 3 review worksheet due at start of class':
        who=name_for(row,profile)
        if who and label=='tomorrow':
            return f"{who}, remember to pack your Unit 3 math review worksheet tonight. It's due at the start of class tomorrow."
        return (who+', ' if who else '')+f'your Unit 3 math review worksheet is due at the start of class {label}.'
    if t=='BMS Math 6/7: Dividing fractions assessment':
        who=name_for(row,profile)
        return (who+', ' if who else '')+f'your math assessment on dividing fractions is {label}.'
    if t=='Johnson School: RSVP for Winter Chorus Concert by Dec 18' and when==date(2026,12,18):
        who=name_for(row,profile,'Johnson Elementary')
        concert=who+"'s winter chorus concert at Johnson School" if who else 'the Johnson School winter chorus concert'
        return f"And grown-ups, if you're going to {concert}, remember to RSVP by {spoken_date(when)}."
    text=natural(row['text'])
    who=name_for(row,profile)
    if who and not re.search(r'\b'+re.escape(who)+r'\b',text,re.I):
        text=who+', '+text
    return text+'.'

def queued_sparkle(day,now):
    if day!=now.date()+timedelta(days=1):return None
    from services.sparkle_service import _load_json_state, SPARKLE_POOL_KEY, SPARKLE_TODAY_KEY, _clean_sparkle
    try:
        today=_load_json_state(SPARKLE_TODAY_KEY,{})
        if today.get('date')!=now.date().isoformat():return None
        pool=_load_json_state(SPARKLE_POOL_KEY,{})
        if pool.get('source')=='local':
            return _clean_sparkle(pool['items'][0]['content'])
    except Exception:
        return None

# Use the local briefing date so previews, retries and playback agree.
# Interleave jokes, observations, facts and encouragement.
MORNING_CLOSINGS = (
    "What do you call a snowman in July? A puddle! See if you can get someone to giggle today, kids. We love you!",
    "Ever notice how a wave can travel all the way across a crowded room? Send one to someone who looks like they could use a friend today.",
    "Here's a fun fact. Butterflies taste with their feet! Imagine stepping in your breakfast to see if you like it. Stay curious, kids!",
    "If something feels tricky today, try adding one little word. I can't do it yet. That little yet leaves room for all the things you're going to learn.",
    "What did one wall say to the other? I'll meet you at the corner! Have a great day, and save a funny story for dinner.",
    "Sometimes the best part of a book is telling someone else what happened. Hope you find a story worth sharing today!",
    "Did you know a day has fourteen hundred and forty minutes? It only takes one to make someone feel welcome. You've got time for that!",
    "Somewhere in your day, take a second to think, hey, I did that! Even the little wins count. We're proud of you.",
    "Why did the banana go to the doctor? It wasn't peeling well! Hope your day is a whole bunch of fun.",
    "You know that feeling when someone saves you a seat? You can give somebody that feeling today. Have a good one, kids!",
    "Here's a word trick. Spell stressed backwards and you get desserts. Now that's a pretty sweet turnaround! Enjoy your day.",
    "If you get stuck, try asking someone to show you the first step. You can figure out the next one together. We're cheering for you!",
    "What do you call a bear with no teeth? A gummy bear! Take a big smile with you today, kids.",
    "A puddle can fit the whole sky inside it if you look at it just right. Keep an eye out for little surprises today.",
    "Did you know an octopus has three hearts? That's a lot of love to go with all those arms. Sending you a big hug today!",
    "Think of something you can do now that used to be hard. Remember that feeling when you try something new today.",
    "Why did the music teacher need a ladder? To reach the high notes! Go find a reason to sing today.",
    "It's funny how a song can take you right back to a favorite day. I wonder what song you'll remember from today. Have a good one!",
    "Here's a little math magic. One plus three plus five plus seven makes sixteen. That's a four by four square! Keep looking for patterns today.",
    "It's okay to be the first one to say hello. Someone else might be hoping you will. Go make a new friend!",
    "What do clouds wear under their raincoats? Thunderwear! Hope that gave you a laugh. Have a wonderful day!",
    "A good question can get a whole room talking. If you find yourself wondering why today, go ahead and ask!",
    "Did you know the moon shines by reflecting sunlight? You can pass along a little brightness too. Share a smile today!",
    "When you make a mistake, take a breath and try again. We're proud of you for sticking with it, kids.",
    "What kind of tree fits in your hand? A palm tree! High fives all around. Have a fantastic day!",
    "Ever notice how the walk back feels shorter once you know the way? New things get easier with practice. Keep going!",
    "Here's a fun fact. A cube has six faces, and none of them has a nose! See how many cubes you can spot today.",
    "If a friend does something really well today, tell them what you noticed. It might be the best part of their day.",
    "Why couldn't the bicycle stand up by itself? It was two tired! Hope you're ready to roll, kids. Have a great day!",
    "Sometimes the person laughing hardest at a joke is the one telling it. That's half the fun. Find something to laugh about today!",
    "Did you know a rainbow is actually part of a circle? There's often more to see than you think. Keep wondering, kids!",
    "You don't have to have all the answers today. Bring your questions, bring your ideas, and most of all, be yourself.",
    "What did the ocean say to the beach? Nothing. It just waved! Here's a big wave from home. Enjoy your day!",
    "A drawing starts with one little mark on a blank page. I wonder what you'll get started today. Have fun with it!",
    "Here's a word you can read in both directions. Racecar! Can you think of another one? Bring your best answer home tonight.",
    "If someone looks left out, try four little words. Want to join us? You might make a new friend today.",
    "What do you call a sleeping dinosaur? A dino-snore! Now that everyone's awake, go have an awesome day!",
    "Ever notice how much faster cleanup goes when everybody grabs something? Look for a chance to lend a hand today.",
    "Did you know bees have five eyes? Two big ones and three little ones. Keep your own two eyes open for something amazing today!",
    "You can be a little nervous and still be brave. Take it one step at a time today. You've got a whole family cheering you on.",
    "Why was the math book feeling sad? It had too many problems! If you run into one today, remember you can ask for help.",
    "A favorite pencil gets shorter every time you sharpen it. Just think of all the ideas that came out of it! Go dream up a good one today.",
    "Here's a fun fact. A triangle has three sides, but you can cut off one corner and end up with four! Try drawing it. Have fun exploring!",
    "Think of someone who helped you this week. A quick thank you might make them smile all day. We love you, kids!",
    "What kind of key opens a banana? A monkey! Hope you find something delightfully silly in your day.",
    "Sometimes all it takes to turn a bad morning around is hearing your favorite song. What would you put on the family playlist today?",
    "Did you know sound travels faster in water than in air? Imagine an underwater concert! Keep asking those great questions, kids.",
    "If the morning gets off to a bumpy start, you can always start fresh at lunch. There's plenty of good day left.",
    "What did the zero say to the eight? Nice belt! Take that one to lunch and see who gets it first. Have fun today!",
    "Ever notice how everyone sees something different in the same cloud? That's what makes your ideas worth sharing. Let's hear yours today!",
    "Here's a tiny time trick. A million seconds is more than eleven days. A billion seconds is more than thirty years! Make a few seconds count with a hug today.",
    "Pick one thing you'd like to get a little better at today. Even five minutes of practice is a start. We're rooting for you!",
    "Why did the cookie go to the nurse? It felt a little crummy! Hope your day is full of sweet surprises.",
    "The best part of a game can be the funny thing that happened halfway through. Enjoy the playing today, whatever the score.",
    "Did you know the letters in listen can be rearranged to spell silent? Give somebody your full attention today. It's a lovely gift.",
    "When you see someone trying hard today, give them a little cheer. You know how good it feels to have someone on your side!",
    "How do you get a squirrel to like you? Act a little nuts! Go ahead and let your silly side out today.",
    "Sometimes the smallest things make the best dinner stories. Keep an eye out for a moment you want to tell us about tonight!",
    "Here's a fun fact. The sun is a star, and it's the closest one to Earth. So even in the daytime, you've got a star nearby. Shine bright, kids!",
    "Whatever happens today, remember there's a place at home where you're loved just as you are. Have a wonderful day, kids!",
)

def closing_for(day):
    offset=(day-date(2026,12,16)).days
    return MORNING_CLOSINGS[offset % len(MORNING_CLOSINGS)]
