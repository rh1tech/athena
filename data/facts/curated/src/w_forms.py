# singular plural, comma separated
IRR_PLURAL = """child children, man men, woman women, person people, mouse mice, goose geese, tooth teeth,
foot feet, ox oxen, louse lice, sheep sheep, deer deer, fish fish, moose moose, salmon salmon, trout trout,
cod cod, squid squid, bison bison, aircraft aircraft, spacecraft spacecraft, series series, species species,
cactus cacti, fungus fungi, nucleus nuclei, radius radii, stimulus stimuli, alumnus alumni, octopus octopuses,
analysis analyses, basis bases, crisis crises, thesis theses, oasis oases, diagnosis diagnoses, axis axes,
hypothesis hypotheses, parenthesis parentheses, phenomenon phenomena, criterion criteria, datum data,
medium media, bacterium bacteria, curriculum curricula, memorandum memoranda, appendix appendices,
index indices, matrix matrices, vertex vertices, larva larvae, antenna antennae, formula formulas,
knife knives, wife wives, life lives, leaf leaves, loaf loaves, half halves, wolf wolves, calf calves,
shelf shelves, elf elves, self selves, thief thieves, scarf scarves, hoof hooves, wharf wharves,
roof roofs, chief chiefs, cliff cliffs, belief beliefs, chef chefs, proof proofs, giraffe giraffes,
potato potatoes, tomato tomatoes, hero heroes, echo echoes, volcano volcanoes, torpedo torpedoes,
veto vetoes, mosquito mosquitoes, domino dominoes, buffalo buffaloes, mango mangoes, tornado tornadoes,
photo photos, piano pianos, radio radios, video videos, zoo zoos, kangaroo kangaroos, kilo kilos,
memo memos, studio studios, avocado avocados, cello cellos, solo solos, igloo igloos, logo logos,
die dice, penny pence, passerby passersby, mother-in-law mothers-in-law, son-in-law sons-in-law,
dwarf dwarfs, hippopotamus hippopotamuses, ox oxen, quiz quizzes, bus buses, gas gases, fez fezzes"""

# regular nouns: singular plural (written out on purpose; rule mistakes get memorised)
REG_PLURAL = """cat cats, dog dogs, book books, car cars, tree trees, house houses, apple apples, bird birds,
girl girls, boy boys, day days, toy toys, key keys, monkey monkeys, donkey donkeys, valley valleys,
chimney chimneys, turkey turkeys, journey journeys, play plays, ray rays, tray trays, guy guys,
baby babies, city cities, lady ladies, party parties, story stories, puppy puppies, family families,
country countries, body bodies, cherry cherries, berry berries, fly flies, sky skies, spy spies,
army armies, penny pennies, pony ponies, lorry lorries, library libraries, factory factories,
butterfly butterflies, strawberry strawberries, dictionary dictionaries, battery batteries,
box boxes, fox foxes, tax taxes, wax waxes, bush bushes, dish dishes, wish wishes, brush brushes,
church churches, watch watches, match matches, beach beaches, bench benches, lunch lunches, peach peaches,
witch witches, switch switches, sandwich sandwiches, inch inches, branch branches, coach coaches,
glass glasses, class classes, dress dresses, kiss kisses, boss bosses, address addresses, princess princesses,
waitress waitresses, actress actresses, business businesses, lens lenses, plus pluses, virus viruses,
bonus bonuses, circus circuses, campus campuses, chorus choruses, iris irises, atlas atlases,
pen pens, cup cups, hat hats, bed beds, door doors, window windows, chair chairs, table tables,
lamp lamps, clock clocks, phone phones, shoe shoes, sock socks, shirt shirts, coat coats, bag bags,
ball balls, game games, bike bikes, train trains, plane planes, boat boats, ship ships, truck trucks,
road roads, bridge bridges, river rivers, lake lakes, hill hills, mountain mountains, island islands,
star stars, planet planets, moon moons, cloud clouds, flower flowers, plant plants, seed seeds,
egg eggs, cake cakes, cookie cookies, banana bananas, orange oranges, lemon lemons, grape grapes,
carrot carrots, onion onions, bean beans, pea peas, nut nuts, pie pies, pizza pizzas, bottle bottles,
friend friends, teacher teachers, doctor doctors, nurse nurses, farmer farmers, king kings, queen queens,
prince princes, brother brothers, sister sisters, uncle uncles, aunt aunts, cousin cousins, parent parents,
hand hands, arm arms, leg legs, eye eyes, ear ears, nose noses, finger fingers, toe toes, head heads,
heart hearts, bone bones, cow cows, horse horses, pig pigs, duck ducks, frog frogs, snake snakes,
lion lions, tiger tigers, bear bears, elephant elephants, zebra zebras, camel camels, rabbit rabbits,
bee bees, ant ants, spider spiders, shark sharks, whale whales, word words, letter letters, number numbers,
song songs, picture pictures, idea ideas, question questions, answer answers, problem problems,
school schools, shop shops, park parks, garden gardens, farm farms, town towns, street streets,
computer computers, robot robots, idea ideas, dream dreams, minute minutes, hour hours, week weeks,
month months, year years, name names, color colors, shape shapes, circle circles, square squares,
triangle triangles, line lines, dot dots, page pages, map maps, flag flags, coin coins, gift gifts,
candle candles, stone stones, rock rocks, shell shells, wave waves, wing wings, tail tails, nest nests,
toothbrush toothbrushes, rainbow rainbows,
cloud clouds, castle castles, dragon dragons, giant giants, fairy fairies, ghost ghosts, pirate pirates,
treasure treasures, jewel jewels, crown crowns, sword swords, shield shields, horse horses, knight knights"""

# base past past_participle; irregular and regular mixed, all written out
VERBS = """be was/were been|have had had|do did done|say said said|go went gone|get got got|make made made
know knew known|think thought thought|take took taken|see saw seen|come came come|want wanted wanted
look looked looked|use used used|find found found|give gave given|tell told told|work worked worked
call called called|try tried tried|ask asked asked|need needed needed|feel felt felt|become became become
leave left left|put put put|mean meant meant|keep kept kept|let let let|begin began begun
seem seemed seemed|help helped helped|talk talked talked|turn turned turned|start started started
show showed shown|hear heard heard|play played played|run ran run|move moved moved|like liked liked
live lived lived|believe believed believed|hold held held|bring brought brought|happen happened happened
write wrote written|sit sat sat|stand stood stood|lose lost lost|pay paid paid|meet met met
include included included|continue continued continued|set set set|learn learned learned|change changed changed
lead led led|understand understood understood|watch watched watched|follow followed followed|stop stopped stopped
create created created|speak spoke spoken|read read read|spend spent spent|grow grew grown
open opened opened|walk walked walked|win won won|offer offered offered|remember remembered remembered
love loved loved|consider considered considered|appear appeared appeared|buy bought bought|wait waited waited
serve served served|die died died|send sent sent|expect expected expected|build built built
stay stayed stayed|fall fell fallen|cut cut cut|reach reached reached|kill killed killed
remain remained remained|suggest suggested suggested|raise raised raised|pass passed passed|sell sold sold
require required required|report reported reported|decide decided decided|pull pulled pulled|break broke broken
eat ate eaten|drink drank drunk|swim swam swum|sing sang sung|ring rang rung|sink sank sunk
drive drove driven|ride rode ridden|rise rose risen|fly flew flown|draw drew drawn|throw threw thrown
blow blew blown|wear wore worn|tear tore torn|bear bore borne|swear swore sworn|steal stole stolen
choose chose chosen|freeze froze frozen|wake woke woken|forget forgot forgotten|forgive forgave forgiven
hide hid hidden|bite bit bitten|shake shook shaken|fight fought fought|catch caught caught|teach taught taught
seek sought sought|sleep slept slept|sweep swept swept|weep wept wept|creep crept crept|kneel knelt knelt
feed fed fed|bleed bled bled|breed bred bred|flee fled fled|lend lent lent|bend bent bent
shoot shot shot|light lit lit|slide slid slid|hang hung hung|dig dug dug|stick stuck stuck
sting stung stung|swing swung swung|spin spun spun|cling clung clung|wring wrung wrung|strike struck struck
hit hit hit|hurt hurt hurt|cost cost cost|shut shut shut|spread spread spread|burst burst burst
quit quit quit|bet bet bet|split split split|fit fit fit|beat beat beaten|lie lay lain
lay laid laid|tread trod trodden|mistake mistook mistaken|undo undid undone|overcome overcame overcome
withdraw withdrew withdrawn|forbid forbade forbidden|arise arose arisen|dive dove dived|shine shone shone
deal dealt dealt|dream dreamed dreamed|lean leaned leaned|leap leaped leaped|spell spelled spelled|burn burned burned
smell smelled smelled|spill spilled spilled|spoil spoiled spoiled|grind ground ground|wind wound wound|bind bound bound
add added added|agree agreed agreed|allow allowed allowed|answer answered answered|arrive arrived arrived
bake baked baked|borrow borrowed borrowed|brush brushed brushed|camp camped camped|carry carried carried
chase chased chased|cheer cheered cheered|clap clapped clapped|clean cleaned cleaned|climb climbed climbed
close closed closed|cook cooked cooked|copy copied copied|count counted counted|cover covered covered
cross crossed crossed|cry cried cried|dance danced danced|delay delayed delayed|destroy destroyed destroyed
drop dropped dropped|dress dressed dressed|dry dried dried|enjoy enjoyed enjoyed|enter entered entered
explain explained explained|fill filled filled|finish finished finished|fix fixed fixed|float floated floated
fold folded folded|fry fried fried|hate hated hated|hop hopped hopped|hope hoped hoped|hug hugged hugged
hunt hunted hunted|hurry hurried hurried|invent invented invented|invite invited invited|join joined joined
jump jumped jumped|kick kicked kicked|kiss kissed kissed|knock knocked knocked|laugh laughed laughed
lift lifted lifted|listen listened listened|lock locked locked|marry married married|mix mixed mixed
nod nodded nodded|obey obeyed obeyed|pack packed packed|paint painted painted|park parked parked
pick picked picked|plan planned planned|plant planted planted|pour poured poured|pray prayed prayed
prefer preferred preferred|push pushed pushed|rain rained rained|relax relaxed relaxed|reply replied replied
rob robbed robbed|rub rubbed rubbed|rush rushed rushed|save saved saved|scream screamed screamed
share shared shared|shop shopped shopped|shout shouted shouted|skip skipped skipped|smile smiled smiled
snow snowed snowed|sneeze sneezed sneezed|spy spied spied|stay stayed stayed|step stepped stepped
study studied studied|swap swapped swapped|talk talked talked|taste tasted tasted|thank thanked thanked
touch touched touched|travel traveled traveled|trip tripped tripped|tidy tidied tidied|type typed typed
visit visited visited|wash washed washed|wave waved waved|whisper whispered whispered|wish wished wished
worry worried worried|yell yelled yelled|zip zipped zipped|admit admitted admitted|commit committed committed
control controlled controlled|occur occurred occurred|refer referred referred|regret regretted regretted|permit permitted permitted
beg begged begged|grab grabbed grabbed|hum hummed hummed|jog jogged jogged|pat patted patted|pop popped popped
rip ripped ripped|shrug shrugged shrugged|slip slipped slipped|stir stirred stirred|tap tapped tapped|wrap wrapped wrapped
open opened opened|happen happened happened|offer offered offered|enter entered entered|visit visited visited|listen listened listened
bury buried buried|apply applied applied|deny denied denied|rely relied relied|supply supplied supplied|multiply multiplied multiplied
play played played|pray prayed prayed|stay stayed stayed|enjoy enjoyed enjoyed|employ employed employed|annoy annoyed annoyed
argue argued argued|believe believed believed|change changed changed|close closed closed|dance danced danced|bake baked baked
fake faked faked|joke joked joked|smoke smoked smoked|vote voted voted|wipe wiped wiped|tie tied tied
bring brought brought|swim swam swum|sew sewed sewn|mow mowed mown
show showed shown|prove proved proven|melt melted melted|boil boiled boiled|heat heated heated|warm warmed warmed
cool cooled cooled|fear feared feared|trust trusted trusted|guess guessed guessed|hug hugged hugged|kneel knelt knelt"""

# adjective comparative superlative
ADJ = """big bigger biggest|small smaller smallest|tall taller tallest|short shorter shortest|long longer longest
fast faster fastest|slow slower slowest|old older oldest|young younger youngest|new newer newest
good better best|bad worse worst|far farther farthest|little less least|many more most|much more most
hot hotter hottest|cold colder coldest|warm warmer warmest|cool cooler coolest|wet wetter wettest
dry drier driest|happy happier happiest|sad sadder saddest|easy easier easiest|hard harder hardest
heavy heavier heaviest|light lighter lightest|dark darker darkest|bright brighter brightest|strong stronger strongest
weak weaker weakest|rich richer richest|poor poorer poorest|high higher highest|low lower lowest
wide wider widest|narrow narrower narrowest|deep deeper deepest|thick thicker thickest|thin thinner thinnest
fat fatter fattest|large larger largest|tiny tinier tiniest|near nearer nearest
early earlier earliest|late later latest|loud louder loudest|quiet quieter quietest|clean cleaner cleanest
dirty dirtier dirtiest|pretty prettier prettiest|ugly uglier ugliest|funny funnier funniest|busy busier busiest
lazy lazier laziest|angry angrier angriest|hungry hungrier hungriest|noisy noisier noisiest|tidy tidier tidiest
lucky luckier luckiest|silly sillier silliest|sunny sunnier sunniest|windy windier windiest|rainy rainier rainiest
cloudy cloudier cloudiest|friendly friendlier friendliest|simple simpler simplest|gentle gentler gentlest|clever cleverer cleverest
kind kinder kindest|nice nicer nicest|brave braver bravest|safe safer safest|wise wiser wisest
large larger largest|fine finer finest|close closer closest|strange stranger strangest|cute cuter cutest
sweet sweeter sweetest|sour sourer sourest|soft softer softest|smooth smoother smoothest|rough rougher roughest
sharp sharper sharpest|smart smarter smartest|cheap cheaper cheapest|full fuller fullest|great greater greatest
proud prouder proudest|calm calmer calmest|fresh fresher freshest|clear clearer clearest|plain plainer plainest
red redder reddest|sad sadder saddest|mad madder maddest|flat flatter flattest|slim slimmer slimmest
beautiful more beautiful most beautiful|important more important most important|expensive more expensive most expensive
interesting more interesting most interesting|dangerous more dangerous most dangerous|difficult more difficult most difficult
famous more famous most famous|careful more careful most careful|comfortable more comfortable most comfortable
exciting more exciting most exciting|boring more boring most boring|delicious more delicious most delicious
modern more modern most modern|popular more popular most popular|powerful more powerful most powerful
useful more useful most useful|helpful more helpful most helpful|honest more honest most honest
polite more polite most polite|patient more patient most patient|wonderful more wonderful most wonderful
intelligent more intelligent most intelligent|colorful more colorful most colorful|peaceful more peaceful most peaceful
handsome more handsome most handsome|nervous more nervous most nervous|famous more famous most famous"""

# word: three rhymes
RHYME = """cat: hat, bat, mat|dog: log, frog, fog|sun: fun, run, bun|tree: bee, sea, key|cake: lake, make, bake
star: car, far, jar|moon: spoon, soon, noon|ball: tall, wall, fall|day: play, say, way|night: light, kite, bright
red: bed, head, bread|blue: shoe, glue, true|green: bean, queen, clean|book: look, cook, hook|bear: chair, hair, pear
fish: dish, wish, swish|mouse: house, blouse, spouse|boat: coat, goat, float|rain: train, chain, brain|snow: go, slow, grow
king: ring, sing, wing|bell: well, shell, smell|hop: top, mop, stop|bug: rug, mug, hug|pig: big, dig, wig
fox: box, socks, rocks|hen: pen, ten, men|bee: tree, see, free|cow: now, how, wow|duck: truck, luck, stuck
cheese: please, trees, knees|bread: red, head, bed|nose: rose, toes, goes|hand: sand, land, band|feet: sweet, seat, meet
fun: sun, run, bun|play: day, say, may|jump: bump, lump, pump|sad: glad, mad, dad|bright: night, light, sight
sky: fly, high, pie|hat: cat, bat, flat|door: floor, more, four|car: star, far, bar|ring: king, sing, thing
rose: nose, toes, close|ice: nice, mice, rice|game: name, same, came|pen: hen, ten, when|cup: up, pup, buttercup
lake: cake, make, snake|bat: cat, hat, rat|light: kite, bite, white|sleep: deep, keep, sheep|rock: sock, clock, lock
fair: chair, bear, hair|clown: crown, town, down|wing: sing, king, ring|boat: goat, coat, note|tail: mail, nail, snail
cold: gold, old, bold|hill: will, fill, still|sand: hand, band, land|bake: cake, lake, take|ten: men, hen, then
seat: feet, meet, heat|bone: phone, cone, stone|bee: tea, me, sea|spoon: moon, soon, tune|top: hop, pop, mop
house: mouse, blouse, grouse|frog: log, dog, jog|bug: hug, mug, rug|bike: like, hike, strike|kite: light, bite, night
pie: sky, fly, tie|shoe: blue, two, zoo|chair: bear, hair, pair|cake: bake, shake, wake|dish: fish, wish, swish
corn: horn, born, torn|bun: sun, run, fun|wall: ball, call, hall|cat: sat, fat, mat|goat: boat, coat, throat
train: rain, plain, brain|jar: star, car, far|park: dark, bark, shark|nest: best, rest, test|whale: tail, sail, pale
toy: boy, joy, enjoy|bell: sell, tell, well|clock: rock, sock, block|hat: mat, pat, that|flower: tower, power, shower
"""

# word: kid-dictionary definition
DESCRIBE = """apple: a round fruit that is red, green or yellow
banana: a long curved yellow fruit
bread: a food made from flour, water and yeast and baked in an oven
milk: a white drink that comes from cows and other animals
water: a clear liquid that we drink and that falls as rain
sun: the star that gives Earth light and heat
moon: the round object that goes around the Earth and shines at night
star: a huge ball of burning gas far away in space
rain: drops of water that fall from clouds
snow: soft white flakes of frozen water that fall from the sky
cloud: a white or grey mass of tiny water drops floating in the sky
tree: a tall plant with a wooden trunk, branches and leaves
flower: the colourful part of a plant that makes seeds
grass: short green plants that cover lawns and fields
river: a large stream of water that flows into a sea or lake
ocean: a very large area of salt water
mountain: a very high hill
island: land with water all around it
desert: a dry place with very little rain
forest: a large area covered with trees
house: a building where people live
school: a place where children go to learn
book: pages with words or pictures, held together inside a cover
pencil: a thin stick of wood with graphite inside, used for writing
chair: a seat for one person with a back and usually four legs
table: a piece of furniture with a flat top and legs
bed: a piece of furniture that you sleep on
door: something that you open and close to go in or out of a room
window: an opening in a wall with glass that lets in light
car: a machine with four wheels and an engine that carries people on roads
bus: a big vehicle that carries many people
train: a line of carriages pulled along a railway by an engine
plane: a machine with wings that flies through the air
boat: a small vessel that floats and carries people on water
ship: a big boat that sails on the sea
bicycle: a vehicle with two wheels that you ride by pushing pedals
computer: a machine that stores information and follows instructions called programs
phone: a device you use to talk to people far away
clock: a machine that shows the time
money: coins and paper notes used to buy things
friend: a person you like and who likes you
family: a group of people who are related, such as parents and children
doctor: a person whose job is to help sick people get better
teacher: a person whose job is to help people learn
farmer: a person who grows crops or keeps animals on a farm
king: a man who rules a country, usually because his family did
queen: a woman who rules a country, or the wife of a king
city: a large and busy town
country: a land with its own government, or the area outside towns
map: a drawing that shows where places are
music: sounds arranged in a pleasing way, made by singing or playing instruments
song: a short piece of music with words
piano: a large instrument with black and white keys
guitar: an instrument with strings that you pluck or strum
drum: an instrument that you hit with sticks or your hands
game: an activity you play for fun, usually with rules
ball: a round object that you throw, kick or hit in games
toy: an object that children play with
robot: a machine that can do jobs by itself
dream: pictures and stories in your mind while you sleep
idea: a thought or plan in your mind
question: something you ask to find out an answer
answer: what you say or write when someone asks a question
word: a group of letters that has a meaning
letter: a sign like A or B used to write words, or a written message
number: a word or sign like 3 or seven used for counting
time: what we measure in seconds, minutes and hours
day: the time from one midnight to the next, 24 hours
week: seven days
month: about four weeks; there are twelve months in a year
year: twelve months, the time the Earth takes to go around the Sun
birthday: the day each year when you remember the day you were born
holiday: a day or time when you do not have to work or go to school
summer: the warmest season of the year
winter: the coldest season of the year
spring: the season after winter, when plants start to grow
autumn: the season after summer, when leaves fall; also called fall
breakfast: the first meal of the day
lunch: a meal eaten in the middle of the day
dinner: the main meal of the day, usually in the evening
egg: an oval object laid by birds and some other animals; we can eat hens' eggs
cheese: a food made from milk
honey: a sweet sticky food made by bees
sugar: a sweet white or brown food
salt: a white substance that makes food taste salty
soup: a hot liquid food made from vegetables or meat
pizza: a flat round bread baked with tomato, cheese and other toppings
cake: a sweet food baked from flour, eggs, sugar and butter
ice cream: a sweet frozen food made from milk or cream
chocolate: a sweet brown food made from cocoa beans
fire: the heat, light and flames made when something burns
ice: water that has frozen solid
wind: air that moves
air: the gas all around us that we breathe
light: what lets us see, like the light from the Sun or a lamp
shadow: a dark shape made when something blocks light
rainbow: an arc of colours in the sky made when sunlight shines through rain
storm: very bad weather with strong wind, rain and sometimes thunder
thunder: the loud noise that comes after lightning
lightning: a bright flash of electricity in the sky during a storm
earth: the planet we live on, or soil
planet: a large round body that moves around a star
space: the huge area beyond the Earth's air where the stars and planets are
rocket: a vehicle that flies into space
astronaut: a person who travels into space
dinosaur: a reptile that lived millions of years ago
castle: a large strong building with thick walls, built long ago
bridge: something built over a river or road so you can cross it
road: a hard path for cars and other vehicles
garden: a piece of land where people grow flowers or vegetables
park: a public area with grass and trees where people can play
library: a place where you can borrow books
hospital: a building where sick or hurt people are looked after
shop: a place where you buy things
market: a place where people buy and sell food and goods, often outdoors
zoo: a place where wild animals are kept so people can see them
farm: land where crops are grown and animals are kept
beach: an area of sand or stones next to the sea
sea: the salt water that covers much of the Earth
lake: a large area of water with land all around it
volcano: a mountain that can throw out hot melted rock called lava
cave: a large hole in the side of a hill or under the ground
gold: a valuable shiny yellow metal
silver: a valuable shiny grey metal
iron: a strong hard metal used to make steel
wood: the hard material that trees are made of
paper: thin material made from wood, used for writing and printing
glass: a hard clear material used to make windows and bottles
plastic: a light strong material made from chemicals
heart: the organ that pumps blood around your body
brain: the organ inside your head that you think with
lungs: the two organs in your chest that you breathe with
bone: one of the hard parts inside your body that make up your skeleton
blood: the red liquid that your heart pumps around your body
tooth: one of the hard white things in your mouth that you bite with
eye: the part of your body that you see with
ear: the part of your body that you hear with
nose: the part of your face that you smell and breathe with
hand: the part at the end of your arm with fingers and a thumb
foot: the part at the end of your leg that you stand on
hair: the thin threads that grow on your head and body
skin: the outer covering of your body
smile: the happy look on your face when the corners of your mouth turn up
laugh: the sound you make when something is funny
happy: feeling good and pleased
sad: feeling unhappy
angry: feeling very cross
afraid: feeling fear
brave: not afraid of danger
kind: friendly and caring to others
clever: quick to learn and understand
lazy: not wanting to work
polite: having good manners
honest: always telling the truth
big: large in size
small: little in size
fast: moving quickly
slow: not moving quickly
hot: having a high temperature
cold: having a low temperature
heavy: weighing a lot
light: not weighing much, or not dark
loud: making a lot of noise
quiet: making little or no noise
run: to move quickly on your feet
walk: to move by putting one foot in front of the other
jump: to push yourself off the ground into the air
swim: to move through water using your arms and legs
fly: to move through the air
eat: to put food in your mouth and swallow it
drink: to take liquid into your mouth and swallow it
sleep: to rest with your eyes closed, not awake
read: to look at words and understand them
write: to put letters or words on paper or a screen
draw: to make a picture with a pencil or pen
sing: to make music with your voice
dance: to move your body to music
think: to use your mind
learn: to find out about something or how to do it
teach: to help someone learn
help: to make it easier for someone to do something
share: to let someone use something that you have
build: to make something by putting parts together
cook: to make food ready to eat by heating it
clean: to remove dirt
grow: to get bigger
give: to hand something to someone
borrow: to take something you will give back
lend: to give something that will be given back to you
win: to come first in a game or race
lose: to not win, or to not be able to find something
forget: to not remember
remember: to keep something in your mind
listen: to pay attention to sounds
look: to turn your eyes towards something
smell: to notice something with your nose
taste: to notice the flavour of food in your mouth
touch: to feel something with your hand
hide: to go where no one can see you
seek: to look for
dream: to see pictures in your mind while you sleep
wish: to want something that may not happen
hope: to want something to happen
magnet: a piece of metal that pulls iron and steel towards it
electricity: a kind of energy that makes lights and machines work
battery: a small object that stores electricity
engine: a machine that makes something move
wheel: a round object that turns to move a vehicle
television: a machine that shows pictures and sound sent from far away
radio: a machine that plays sound sent through the air
camera: a device for taking photographs
internet: a huge network that joins computers all over the world
keyboard: the set of keys you press to type on a computer
screen: the flat surface where a computer or TV shows pictures
program: a list of instructions that a computer follows
calendar: a chart showing the days, weeks and months of a year
alphabet: all the letters of a language in order
dictionary: a book that tells you what words mean
poem: a piece of writing with lines that often rhyme
story: a telling of events, real or made up
joke: something you say to make people laugh
secret: something that only a few people know
gift: something you give to someone without asking for payment
party: a time when people meet to eat, play and have fun
wedding: the ceremony when two people get married
baby: a very young child
child: a young person
adult: a grown-up person
grandmother: the mother of your mother or father
grandfather: the father of your mother or father
neighbour: a person who lives near you
police: the people whose job is to keep order and make people obey the law
firefighter: a person whose job is to put out fires
pilot: a person who flies a plane
captain: the leader of a team or the person in charge of a ship or plane
soldier: a person in an army
artist: a person who paints, draws or makes art
scientist: a person who studies how the world works
inventor: a person who makes something new that did not exist before
explorer: a person who travels to new places to find out about them
pirate: a robber who attacks ships at sea
wizard: a man in stories who can do magic
dragon: a big flying monster in stories that breathes fire
giant: a very big strong person in stories
fairy: a tiny magical creature in stories, often with wings
ghost: the spirit of a dead person in stories
monster: a big scary creature in stories
treasure: a collection of gold, jewels and other valuable things
map: a drawing of an area that shows where things are
compass: a tool with a needle that always points north
umbrella: a folding cover you hold over your head to keep off the rain
key: a small piece of metal that opens a lock
lock: something that keeps a door or box shut until you use a key
mirror: a piece of glass in which you can see yourself
soap: a substance you use with water to wash
towel: a piece of cloth for drying yourself
bath: a long container you fill with water and sit in to wash
spoon: a tool with a small bowl at the end, for eating soup
fork: a tool with points, for picking up food
knife: a tool with a sharp blade, for cutting
plate: a flat dish that you eat food from
cup: a small container that you drink from
bottle: a container with a narrow neck, for liquids
basket: a container made of woven strips, for carrying things
box: a container with flat sides
bag: a soft container for carrying things
coat: a warm piece of clothing you wear over other clothes
hat: something you wear on your head
shoe: something you wear on your foot
glove: a covering for your hand with a part for each finger
sock: a soft covering for your foot that you wear inside a shoe
"""
