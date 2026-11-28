# Opposite pairs, "a b" per item; one pair per entry, both directions are valid.
OPP = """hot cold|big small|tall short|long short|fast slow|happy sad|up down|in out|on off|open closed
day night|black white|light dark|light heavy|good bad|old new|old young|rich poor|full empty|wet dry
hard soft|hard easy|high low|near far|early late|first last|left right|right wrong|yes no|true false
win lose|buy sell|give take|push pull|come go|arrive leave|start finish|begin end|above below|over under
inside outside|front back|top bottom|before after|always never|all none|more less|most least|many few|thick thin
fat thin|wide narrow|deep shallow|loud quiet|noisy quiet|clean dirty|strong weak|brave cowardly|kind cruel|polite rude
friend enemy|love hate|laugh cry|smile frown|awake asleep|alive dead|sweet sour|cheap expensive|safe dangerous|sharp blunt
smooth rough|tight loose|straight crooked|north south|east west|summer winter|sunrise sunset|morning evening|boy girl|man woman
king queen|husband wife|brother sister|son daughter|uncle aunt|nephew niece|father mother|male female|question answer|ask answer
accept refuse|add subtract|agree disagree|allow forbid|appear disappear|attack defend|borrow lend|build destroy|catch throw|close open
remember forget|find lose|float sink|freeze melt|hide seek|include exclude|increase decrease|enter exit|import export|inhale exhale
lead follow|lift drop|live die|marry divorce|obey disobey|pass fail|praise blame|raise lower|rise fall|save spend
send receive|shout whisper|sit stand|teach learn|tie untie|wake sleep|work play|walk run|stop go|lock unlock
pack unpack|cover uncover|dress undress|load unload|fold unfold|wrap unwrap|able unable|possible impossible|correct incorrect|happy unhappy
kind unkind|fair unfair|lucky unlucky|tidy untidy|honest dishonest|legal illegal|visible invisible|patient impatient|perfect imperfect|regular irregular
known unknown|common rare|ordinary special|simple complicated|public private|guilty innocent|victory defeat|success failure|war peace|joy sorrow
beginning ending|entrance exit|arrival departure|birth death|day night|heaven hell|hero villain|master servant|teacher student|parent child
plus minus|positive negative|maximum minimum|major minor|multiply divide|odd even|whole part|single double|single married|private public
modern ancient|future past|present absent|permanent temporary|frequent rare|wild tame|raw cooked|fresh stale|ripe unripe|sweet bitter
solid liquid|natural artificial|real fake|genuine fake|heavy light|quick slow|bright dim|shiny dull|interesting boring|exciting boring
calm angry|calm stormy|cheerful gloomy|clever stupid|smart dumb|wise foolish|generous selfish|humble proud|careful careless|busy free
dangerous safe|healthy sick|well ill|asleep awake|tired energetic|hungry full|ugly beautiful|pretty ugly|neat messy
long brief|wide narrow|huge tiny|giant tiny|enormous tiny|large small|little big|full hungry|loose tight|shut open
inner outer|upper lower|forward backward|upstairs downstairs|indoors outdoors|here there|this that|these those|sooner later|now then
cause effect|import export|input output|income expense|profit loss|credit debit|supply demand|rural urban|land sea
sky ground|sun moon|summer winter|spring autumn|wet dry|heat cold|warm cool
gain lose|hit miss|join separate|connect disconnect|like dislike|trust distrust|love hate|believe doubt|admit deny|reward punish
victory defeat|attack retreat|advance retreat|offense defense|top bottom|head tail|heads tails|interior exterior|vertical horizontal|forwards backwards
asleep awake|absent present|ally enemy|amateur professional|ancestor descendant|artificial natural|backward forward|blunt sharp|cautious reckless|ceiling floor
compulsory optional|comedy tragedy|dawn dusk|feast famine|guest host|hire fire|minimum maximum|obedient disobedient|optimist pessimist|predator prey
"""

# Each line: word: synonym, synonym, synonym
SYN = """big: large, huge, great
small: little, tiny, minor
happy: glad, joyful, cheerful
sad: unhappy, gloomy, sorrowful
fast: quick, rapid, speedy
slow: unhurried, sluggish, leisurely
smart: clever, bright, intelligent
pretty: beautiful, lovely, attractive
ugly: unattractive, plain, hideous
angry: mad, cross, furious
scared: afraid, frightened, fearful
brave: bold, courageous, fearless
tired: sleepy, weary, exhausted
hungry: starving, famished, peckish
cold: chilly, cool, freezing
hot: warm, boiling, scorching
good: fine, great, excellent
bad: poor, awful, terrible
nice: pleasant, kind, lovely
funny: amusing, comic, hilarious
quiet: silent, calm, hushed
loud: noisy, booming, deafening
easy: simple, effortless, straightforward
hard: difficult, tough, tricky
old: ancient, aged, elderly
new: fresh, modern, recent
rich: wealthy, well-off, prosperous
poor: needy, penniless, broke
strong: powerful, mighty, sturdy
weak: feeble, frail, faint
start: begin, commence, launch
end: finish, stop, conclude
look: see, watch, observe
say: tell, speak, state
walk: stroll, march, wander
run: sprint, dash, race
jump: leap, hop, spring
eat: dine, munch, feed
talk: speak, chat, converse
help: aid, assist, support
make: build, create, produce
break: smash, crack, shatter
fix: repair, mend, restore
throw: toss, hurl, fling
shout: yell, scream, cry
laugh: giggle, chuckle, chortle
cry: weep, sob, wail
think: believe, consider, ponder
choose: pick, select, decide
keep: hold, save, retain
give: hand, offer, present
get: obtain, receive, gain
take: grab, seize, carry
show: display, reveal, present
hide: conceal, cover, mask
answer: reply, response, respond
ask: question, inquire, request
like: enjoy, love, adore
hate: dislike, detest, loathe
want: wish, desire, crave
need: require, lack, want
close: shut, seal, near
idea: thought, plan, notion
house: home, dwelling, residence
car: automobile, vehicle, auto
friend: pal, buddy, mate
job: work, task, occupation
trip: journey, voyage, tour
road: street, path, way
shop: store, market, boutique
gift: present, offering, donation
mistake: error, slip, blunder
problem: trouble, issue, difficulty
story: tale, account, narrative
noise: sound, din, racket
fear: fright, dread, terror
joy: delight, happiness, glee
anger: rage, fury, temper
child: kid, youngster, youth
woman: lady, female, madam
man: gentleman, male, guy
picture: image, photo, drawing
rock: stone, boulder, pebble
smell: scent, odour, aroma
part: piece, portion, section
whole: entire, complete, total
correct: right, accurate, true
wrong: incorrect, false, mistaken
dirty: filthy, grubby, messy
clean: spotless, tidy, washed
wet: damp, soaked, moist
dry: arid, parched, bone-dry
bright: shiny, brilliant, vivid
dark: dim, gloomy, shadowy
huge: enormous, giant, massive
tiny: minute, little, miniature
calm: peaceful, still, tranquil
kind: caring, gentle, friendly
mean: nasty, unkind, cruel
silly: foolish, daft, goofy
strange: odd, weird, peculiar
important: key, vital, major
interesting: fascinating, absorbing, gripping
boring: dull, tedious, tiresome
great: wonderful, excellent, superb
quick: fast, swift, speedy
sure: certain, positive, confident
ready: prepared, set, willing
busy: occupied, active, engaged
lazy: idle, sluggish, inactive
sleepy: drowsy, tired, dozy
afraid: scared, frightened, fearful
sick: ill, unwell, poorly
well: healthy, fit, fine
glad: happy, pleased, delighted
crazy: mad, wild, insane
honest: truthful, sincere, frank
polite: courteous, well-mannered, respectful
rude: impolite, cheeky, insolent
proud: pleased, satisfied, honoured
shy: timid, bashful, reserved
famous: well-known, celebrated, renowned
fat: plump, chubby, stout
thin: slim, slender, skinny
tall: high, lofty, towering
short: brief, small, little
fair: just, equal, even
wise: sensible, clever, learned
gentle: soft, mild, tender
rough: coarse, bumpy, harsh
smooth: even, flat, sleek
sharp: pointed, keen, cutting
neat: tidy, orderly, trim
messy: untidy, cluttered, sloppy
cheap: inexpensive, low-cost, cut-price
expensive: costly, dear, pricey
safe: secure, protected, unharmed
dangerous: risky, unsafe, perilous
beautiful: lovely, pretty, gorgeous
delicious: tasty, yummy, scrumptious
wonderful: marvellous, amazing, fantastic
terrible: awful, dreadful, horrible
excited: thrilled, eager, keen
worried: anxious, nervous, uneasy
surprised: amazed, astonished, shocked
lucky: fortunate, blessed, charmed
alone: lonely, solo, by yourself
begin: start, commence, open
finish: end, complete, conclude
build: make, construct, assemble
destroy: wreck, ruin, demolish
gather: collect, assemble, group
hurry: rush, hasten, dash
grab: snatch, seize, grip
shake: tremble, shiver, quiver
yell: shout, scream, holler
stop: halt, cease, quit
move: shift, go, travel
learn: study, discover, find out
try: attempt, test, have a go
win: triumph, succeed, beat
lose: misplace, forfeit, drop
fall: drop, tumble, trip
cut: slice, chop, trim
mix: blend, stir, combine
join: connect, link, unite
own: have, possess, hold
allow: let, permit, enable
stay: remain, wait, linger
leave: go, depart, exit
arrive: come, reach, get to
buy: purchase, get, pay for
sell: trade, market, offer
tell: inform, notify, say
watch: observe, view, look at
listen: hear, attend, pay attention
smile: grin, beam, smirk
sleep: doze, nap, rest
wake: rouse, waken, stir
shine: glow, gleam, glitter
burn: blaze, scorch, char
freeze: chill, ice, harden
call: phone, ring, name
bring: fetch, carry, deliver
send: post, mail, dispatch
hit: strike, punch, knock
kick: boot, punt, strike
push: shove, press, nudge
pull: tug, drag, haul
carry: hold, bear, transport
drop: fall, let go, release
climb: scale, ascend, clamber
dig: burrow, excavate, scoop
draw: sketch, trace, illustrate
paint: colour, coat, decorate
write: note, scribble, record
read: study, scan, look over
sing: chant, hum, croon
dance: sway, twirl, boogie
play: have fun, frolic, romp
work: labour, toil, job
rest: relax, pause, break
fight: battle, clash, quarrel
argue: quarrel, disagree, bicker
agree: accept, consent, concur
worry: fret, fuss, be anxious
hope: wish, dream, expect
dream: imagine, fantasise, daydream
guess: estimate, suppose, predict
explain: describe, clarify, tell
describe: explain, portray, depict
discover: find, uncover, detect
invent: create, devise, design
protect: guard, defend, shield
attack: assault, charge, strike
escape: flee, get away, break out
follow: chase, pursue, trail
lead: guide, direct, head
seem: appear, look, feel
grow: expand, increase, develop
shrink: reduce, decrease, contract
change: alter, adjust, modify
fill: pack, load, stuff
empty: vacant, bare, hollow
full: filled, packed, crammed
rapid: quick, swift, fast
ancient: very old, antique, prehistoric
modern: new, current, up-to-date
enormous: huge, gigantic, vast
mighty: strong, powerful, great
furious: very angry, enraged, livid
frightened: scared, afraid, terrified
cheerful: happy, bright, merry
gloomy: dark, dull, miserable
clever: smart, bright, intelligent
stupid: foolish, dim, dumb
gorgeous: beautiful, stunning, lovely
awful: terrible, bad, dreadful
nervous: anxious, jumpy, tense
kindness: care, goodness, warmth
courage: bravery, nerve, valour
speed: pace, rate, velocity
"""
