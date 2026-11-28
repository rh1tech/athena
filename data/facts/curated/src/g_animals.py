import json, sys
OUT = sys.argv[1]
# name|plural|class|legs|baby|group|sound|diet|home|fly|swim|eggs|male|female|description
# "-" = none or not sure enough to teach. swim "y" only for animals that live in
# or hunt in water or are well known swimmers; "n" only where clearly true.
A = """dog|dogs|mammal|4|puppy|pack|bark|omnivore|kennel|n|y|n|-|-|A dog is a friendly pet that barks and wags its tail.
cat|cats|mammal|4|kitten|clowder|meow|carnivore|house|n|-|n|tom|queen|A cat is a small furry pet that purrs and catches mice.
cow|cows|mammal|4|calf|herd|moo|herbivore|barn|n|-|n|bull|cow|A cow is a big farm animal that gives us milk.
horse|horses|mammal|4|foal|herd|neigh|herbivore|stable|n|y|n|stallion|mare|A horse is a big strong animal that people can ride.
pig|pigs|mammal|4|piglet|drove|oink|omnivore|sty|n|y|n|boar|sow|A pig is a pink farm animal with a curly tail.
sheep|sheep|mammal|4|lamb|flock|baa|herbivore|fold|n|-|n|ram|ewe|A sheep is a farm animal with thick wool.
goat|goats|mammal|4|kid|herd|bleat|herbivore|farm|n|-|n|billy|nanny|A goat is a farm animal with horns that loves to climb.
chicken|chickens|bird|2|chick|flock|cluck|omnivore|coop|-|n|y|rooster|hen|A chicken is a farm bird that lays eggs.
duck|ducks|bird|2|duckling|flock|quack|omnivore|pond|y|y|y|drake|duck|A duck is a water bird with webbed feet and a flat bill.
goose|geese|bird|2|gosling|gaggle|honk|herbivore|pond|y|y|y|gander|goose|A goose is a big water bird with a long neck.
turkey|turkeys|bird|2|poult|flock|gobble|omnivore|farm|-|n|y|tom|hen|A turkey is a large bird with a red wattle under its beak.
donkey|donkeys|mammal|4|foal|herd|bray|herbivore|stable|n|-|n|jack|jenny|A donkey is a small horse-like animal with long ears.
rabbit|rabbits|mammal|4|kit|colony|-|herbivore|burrow|n|-|n|buck|doe|A rabbit is a small animal with long ears that hops.
hamster|hamsters|mammal|4|pup|-|squeak|omnivore|cage|n|-|n|-|-|A hamster is a small furry pet that stores food in its cheeks.
mouse|mice|mammal|4|pup|mischief|squeak|omnivore|nest|n|y|n|buck|doe|A mouse is a tiny animal with a long thin tail.
rat|rats|mammal|4|pup|mischief|squeak|omnivore|nest|n|y|n|buck|doe|A rat is a rodent that is bigger than a mouse.
lion|lions|mammal|4|cub|pride|roar|carnivore|den|n|-|n|lion|lioness|A lion is a big wild cat; the male has a mane.
tiger|tigers|mammal|4|cub|streak|roar|carnivore|jungle|n|y|n|tiger|tigress|A tiger is the biggest wild cat and has orange fur with black stripes.
leopard|leopards|mammal|4|cub|leap|growl|carnivore|forest|n|y|n|leopard|leopardess|A leopard is a wild cat with spots that can climb trees.
cheetah|cheetahs|mammal|4|cub|coalition|chirp|carnivore|grassland|n|-|n|-|-|A cheetah is the fastest land animal.
jaguar|jaguars|mammal|4|cub|-|roar|carnivore|rainforest|n|y|n|-|-|A jaguar is a big spotted cat from South America that likes water.
elephant|elephants|mammal|4|calf|herd|trumpet|herbivore|savanna|n|y|n|bull|cow|An elephant is the biggest land animal and has a long trunk.
giraffe|giraffes|mammal|4|calf|tower|-|herbivore|savanna|n|-|n|bull|cow|A giraffe is the tallest animal, with a very long neck.
zebra|zebras|mammal|4|foal|dazzle|bark|herbivore|savanna|n|-|n|stallion|mare|A zebra is a horse-like animal with black and white stripes.
hippopotamus|hippopotamuses|mammal|4|calf|bloat|grunt|herbivore|river|n|y|n|bull|cow|A hippopotamus is a huge animal that spends its day in rivers.
rhinoceros|rhinoceroses|mammal|4|calf|crash|snort|herbivore|savanna|n|-|n|bull|cow|A rhinoceros is a big animal with one or two horns on its nose.
gorilla|gorillas|mammal|-|infant|troop|grunt|herbivore|forest|n|-|n|silverback|-|A gorilla is the biggest ape and lives in African forests.
chimpanzee|chimpanzees|mammal|-|infant|troop|hoot|omnivore|forest|n|-|n|-|-|A chimpanzee is a clever ape that can use tools.
monkey|monkeys|mammal|-|infant|troop|chatter|omnivore|trees|n|-|n|-|-|A monkey is a playful animal that climbs trees and often has a tail.
orangutan|orangutans|mammal|-|infant|-|-|omnivore|rainforest|n|-|n|-|-|An orangutan is an ape with orange hair that lives in trees.
bear|bears|mammal|4|cub|sloth|growl|omnivore|den|n|y|n|boar|sow|A bear is a big strong animal with thick fur.
polar bear|polar bears|mammal|4|cub|-|growl|carnivore|Arctic ice|n|y|n|boar|sow|A polar bear is a white bear that lives in the Arctic.
panda|pandas|mammal|4|cub|embarrassment|bleat|herbivore|bamboo forest|n|y|n|boar|sow|A giant panda is a black and white bear from China that eats bamboo.
koala|koalas|mammal|4|joey|-|bellow|herbivore|eucalyptus tree|n|-|n|-|-|A koala is an Australian animal that eats eucalyptus leaves.
kangaroo|kangaroos|mammal|-|joey|mob|-|herbivore|grassland|n|y|n|buck|doe|A kangaroo is an Australian animal that hops and carries its baby in a pouch.
wolf|wolves|mammal|4|pup|pack|howl|carnivore|den|n|y|n|-|-|A wolf is a wild animal like a big dog that lives in a pack.
fox|foxes|mammal|4|kit|skulk|bark|omnivore|den|n|y|n|dog|vixen|A fox is a wild animal with red fur and a bushy tail.
deer|deer|mammal|4|fawn|herd|bellow|herbivore|forest|n|y|n|buck|doe|A deer is a gentle forest animal; the male has antlers.
moose|moose|mammal|4|calf|herd|bellow|herbivore|forest|n|y|n|bull|cow|A moose is the biggest kind of deer.
camel|camels|mammal|4|calf|caravan|grunt|herbivore|desert|n|-|n|bull|cow|A camel is a desert animal with one or two humps.
llama|llamas|mammal|4|cria|herd|hum|herbivore|mountains|n|-|n|-|-|A llama is a woolly animal from South America.
squirrel|squirrels|mammal|4|kit|scurry|chatter|omnivore|drey|n|-|n|buck|doe|A squirrel is a small animal with a bushy tail that collects nuts.
hedgehog|hedgehogs|mammal|4|hoglet|array|snuffle|omnivore|hedge|n|y|n|boar|sow|A hedgehog is a small animal covered in spines.
bat|bats|mammal|2|pup|colony|squeak|-|cave|y|-|n|-|-|A bat is the only mammal that can really fly.
beaver|beavers|mammal|4|kit|colony|-|herbivore|lodge|n|y|n|-|-|A beaver is an animal with big teeth that builds dams in rivers.
otter|otters|mammal|4|pup|romp|whistle|carnivore|holt|n|y|n|-|-|An otter is a playful animal that swims and eats fish.
skunk|skunks|mammal|4|kit|surfeit|-|omnivore|den|n|-|n|buck|doe|A skunk is a black and white animal that sprays a bad smell.
raccoon|raccoons|mammal|4|kit|gaze|chitter|omnivore|tree hollow|n|y|n|boar|sow|A raccoon is an animal with a black mask on its face.
badger|badgers|mammal|4|cub|cete|-|omnivore|sett|n|-|n|boar|sow|A badger is a digging animal with a black and white face.
mole|moles|mammal|4|pup|labour|-|carnivore|tunnel|n|-|n|boar|sow|A mole is a small animal that digs tunnels underground.
whale|whales|mammal|0|calf|pod|song|carnivore|ocean|n|y|n|bull|cow|A whale is a huge sea mammal that breathes air.
blue whale|blue whales|mammal|0|calf|pod|song|carnivore|ocean|n|y|n|bull|cow|The blue whale is the biggest animal that has ever lived.
dolphin|dolphins|mammal|0|calf|pod|click|carnivore|ocean|n|y|n|bull|cow|A dolphin is a clever sea mammal that clicks and whistles.
seal|seals|mammal|0|pup|colony|bark|carnivore|ocean|n|y|n|bull|cow|A seal is a sea mammal with flippers that rests on land.
walrus|walruses|mammal|0|calf|herd|bellow|carnivore|Arctic|n|y|n|bull|cow|A walrus is a big sea mammal with long tusks.
sloth|sloths|mammal|4|-|-|-|herbivore|rainforest trees|n|y|n|-|-|A sloth is a very slow animal that hangs upside down in trees.
armadillo|armadillos|mammal|4|pup|-|-|omnivore|burrow|n|y|n|-|-|An armadillo is an animal with a hard shell made of plates.
anteater|anteaters|mammal|4|pup|-|-|insectivore|grassland|n|y|n|-|-|An anteater has a long sticky tongue for eating ants.
platypus|platypuses|mammal|4|-|-|growl|carnivore|river|n|y|y|-|-|A platypus is an Australian mammal with a duck bill that lays eggs.
hyena|hyenas|mammal|4|cub|clan|laugh|carnivore|savanna|n|-|n|-|-|A hyena is an African animal whose call sounds like laughing.
buffalo|buffalo|mammal|4|calf|herd|grunt|herbivore|grassland|n|y|n|bull|cow|A buffalo is a big wild cow with curved horns.
bison|bison|mammal|4|calf|herd|grunt|herbivore|prairie|n|y|n|bull|cow|A bison is a big shaggy animal of the American prairie.
reindeer|reindeer|mammal|4|calf|herd|grunt|herbivore|tundra|n|y|n|bull|cow|A reindeer is a deer of the cold north; both males and females have antlers.
eagle|eagles|bird|2|eaglet|convocation|screech|carnivore|eyrie|y|-|y|-|-|An eagle is a big bird of prey with sharp eyes.
owl|owls|bird|2|owlet|parliament|hoot|carnivore|tree hollow|y|n|y|-|-|An owl is a bird that hunts at night and can turn its head far round.
penguin|penguins|bird|2|chick|colony|bray|carnivore|Antarctica|n|y|y|-|-|A penguin is a bird that cannot fly but swims very well.
ostrich|ostriches|bird|2|chick|flock|boom|omnivore|savanna|n|-|y|cock|hen|An ostrich is the biggest bird; it cannot fly but runs fast.
parrot|parrots|bird|2|chick|pandemonium|squawk|herbivore|rainforest|y|n|y|-|-|A parrot is a colourful bird that can copy words.
crow|crows|bird|2|chick|murder|caw|omnivore|nest|y|n|y|-|-|A crow is a clever black bird.
pigeon|pigeons|bird|2|squab|flock|coo|herbivore|loft|y|n|y|cock|hen|A pigeon is a grey bird often seen in cities.
dove|doves|bird|2|squab|flight|coo|herbivore|dovecote|y|n|y|-|-|A dove is a gentle bird that is a sign of peace.
swan|swans|bird|2|cygnet|bevy|trumpet|herbivore|lake|y|y|y|cob|pen|A swan is a large white water bird with a long neck.
flamingo|flamingos|bird|2|chick|flamboyance|honk|omnivore|lagoon|y|y|y|-|-|A flamingo is a pink bird that stands on one leg.
peacock|peacocks|bird|2|peachick|muster|scream|omnivore|forest|y|n|y|peacock|peahen|A peacock is a bird with a huge colourful tail.
robin|robins|bird|2|chick|-|chirp|omnivore|nest|y|n|y|-|-|A robin is a small bird with a red breast.
sparrow|sparrows|bird|2|chick|host|chirp|omnivore|nest|y|n|y|-|-|A sparrow is a small brown bird.
hummingbird|hummingbirds|bird|2|chick|charm|hum|omnivore|nest|y|n|y|-|-|A hummingbird is a tiny bird that can fly backwards.
woodpecker|woodpeckers|bird|2|chick|-|drum|omnivore|tree hole|y|n|y|-|-|A woodpecker taps holes in trees with its beak.
hawk|hawks|bird|2|eyas|kettle|screech|carnivore|nest|y|n|y|-|-|A hawk is a bird of prey that hunts small animals.
falcon|falcons|bird|2|eyas|-|cry|carnivore|cliff|y|n|y|tiercel|falcon|The peregrine falcon is the fastest animal when it dives.
vulture|vultures|bird|2|chick|wake|hiss|carnivore|cliff|y|n|y|-|-|A vulture is a big bird that eats dead animals.
seagull|seagulls|bird|2|chick|colony|squawk|omnivore|coast|y|y|y|-|-|A seagull is a noisy bird found by the sea.
pelican|pelicans|bird|2|chick|pod|-|carnivore|coast|y|y|y|-|-|A pelican is a water bird with a big pouch under its beak.
stork|storks|bird|2|chick|muster|clatter|carnivore|nest|y|-|y|-|-|A stork is a tall bird with long legs and a long beak.
kiwi|kiwis|bird|2|chick|-|whistle|omnivore|burrow|n|-|y|-|-|A kiwi is a small bird from New Zealand that cannot fly.
emu|emus|bird|2|chick|mob|boom|omnivore|grassland|n|y|y|-|-|An emu is a big Australian bird that cannot fly.
canary|canaries|bird|2|chick|-|sing|herbivore|cage|y|n|y|-|-|A canary is a small yellow bird that sings.
snake|snakes|reptile|0|snakelet|-|hiss|carnivore|grass|n|y|-|-|-|A snake is a long reptile with no legs.
cobra|cobras|reptile|0|hatchling|quiver|hiss|carnivore|forest|n|y|y|-|-|A cobra is a poisonous snake that can spread a hood.
python|pythons|reptile|0|hatchling|-|hiss|carnivore|forest|n|y|y|-|-|A python is a big snake that squeezes its prey.
crocodile|crocodiles|reptile|4|hatchling|bask|hiss|carnivore|river|n|y|y|-|-|A crocodile is a big reptile with strong jaws that lives in rivers.
alligator|alligators|reptile|4|hatchling|congregation|bellow|carnivore|swamp|n|y|y|bull|cow|An alligator is a big reptile from the swamps of America and China.
turtle|turtles|reptile|4|hatchling|bale|-|omnivore|sea|n|y|y|-|-|A turtle is a reptile with a hard shell.
tortoise|tortoises|reptile|4|hatchling|creep|-|herbivore|land|n|n|y|-|-|A tortoise is a slow land reptile with a hard shell.
lizard|lizards|reptile|4|hatchling|lounge|-|carnivore|rocks|n|-|-|-|-|A lizard is a small reptile with scaly skin and a tail.
chameleon|chameleons|reptile|4|hatchling|-|-|carnivore|trees|n|-|-|-|-|A chameleon is a lizard that can change colour.
iguana|iguanas|reptile|4|hatchling|-|-|herbivore|trees|n|y|y|-|-|An iguana is a large green lizard.
gecko|geckos|reptile|4|hatchling|-|chirp|carnivore|trees|n|-|y|-|-|A gecko is a small lizard that can walk on walls.
frog|frogs|amphibian|4|tadpole|army|croak|carnivore|pond|n|y|y|-|-|A frog is an amphibian that jumps and says ribbit.
toad|toads|amphibian|4|tadpole|knot|croak|carnivore|damp ground|n|y|y|-|-|A toad is like a frog but has dry bumpy skin.
salamander|salamanders|amphibian|4|larva|-|-|carnivore|damp forest|n|y|y|-|-|A salamander is an amphibian that looks like a lizard.
newt|newts|amphibian|4|eft|-|-|carnivore|pond|n|y|y|-|-|A newt is a small amphibian that lives near ponds.
shark|sharks|fish|0|pup|shiver|-|carnivore|ocean|n|y|-|-|-|A shark is a big fish with sharp teeth.
goldfish|goldfish|fish|0|fry|troubling|-|omnivore|bowl|n|y|y|-|-|A goldfish is a small orange pet fish.
salmon|salmon|fish|0|fry|run|-|carnivore|river|n|y|y|-|-|A salmon is a fish that swims up rivers to lay eggs.
tuna|tuna|fish|0|fry|school|-|carnivore|ocean|n|y|y|-|-|A tuna is a big fast sea fish.
clownfish|clownfish|fish|0|fry|school|-|omnivore|coral reef|n|y|y|-|-|A clownfish is an orange and white fish that lives in sea anemones.
seahorse|seahorses|fish|0|fry|herd|-|carnivore|sea grass|n|y|y|-|-|A seahorse is a small fish; the father carries the babies.
eel|eels|fish|0|elver|-|-|carnivore|river|n|y|y|-|-|An eel is a long fish shaped like a snake.
octopus|octopuses|mollusc|8|larva|-|-|carnivore|ocean|n|y|y|-|-|An octopus has eight arms and three hearts.
squid|squid|mollusc|10|larva|school|-|carnivore|ocean|n|y|y|-|-|A squid is a sea animal with ten arms that squirts ink.
jellyfish|jellyfish|cnidarian|0|ephyra|smack|-|carnivore|ocean|n|y|y|-|-|A jellyfish is a soft sea animal that can sting.
starfish|starfish|echinoderm|-|larva|-|-|carnivore|ocean floor|n|y|y|-|-|A starfish is a sea animal usually with five arms.
crab|crabs|crustacean|10|larva|cast|-|omnivore|beach|n|y|y|jimmy|sook|A crab is a sea animal with claws that walks sideways.
lobster|lobsters|crustacean|10|larva|risk|-|omnivore|ocean floor|n|y|y|cock|hen|A lobster is a sea animal with big claws.
shrimp|shrimp|crustacean|10|larva|-|-|omnivore|sea|n|y|y|-|-|A shrimp is a small sea animal with a long body.
snail|snails|mollusc|0|hatchling|escargatoire|-|herbivore|garden|n|-|y|-|-|A snail is a slow animal that carries its shell on its back.
slug|slugs|mollusc|0|-|-|-|herbivore|garden|n|-|y|-|-|A slug is like a snail without a shell.
worm|worms|annelid|0|-|-|-|detritivore|soil|n|-|y|-|-|An earthworm is a long soft animal that lives in the soil.
bee|bees|insect|6|larva|swarm|buzz|herbivore|hive|y|n|y|drone|worker|A bee is an insect that makes honey.
wasp|wasps|insect|6|larva|nest|buzz|omnivore|nest|y|n|y|drone|worker|A wasp is a striped insect that can sting.
ant|ants|insect|6|larva|colony|-|omnivore|anthill|-|n|y|drone|worker|An ant is a tiny insect that lives in a big colony.
butterfly|butterflies|insect|6|caterpillar|kaleidoscope|-|herbivore|garden|y|n|y|-|-|A butterfly is an insect with big colourful wings.
moth|moths|insect|6|caterpillar|-|-|herbivore|garden|y|n|y|-|-|A moth is like a butterfly that flies at night.
fly|flies|insect|6|maggot|swarm|buzz|omnivore|everywhere|y|n|y|-|-|A fly is a small insect that buzzes.
mosquito|mosquitoes|insect|6|larva|swarm|whine|-|water|y|n|y|-|-|A mosquito is a small insect; the females bite.
ladybird|ladybirds|insect|6|larva|loveliness|-|carnivore|garden|y|n|y|-|-|A ladybird is a small red beetle with black spots.
beetle|beetles|insect|6|grub|-|-|omnivore|ground|y|n|y|-|-|A beetle is an insect with hard wing cases.
grasshopper|grasshoppers|insect|6|nymph|cloud|chirp|herbivore|grass|y|n|y|-|-|A grasshopper is an insect that jumps with long back legs.
cricket|crickets|insect|6|nymph|orchestra|chirp|omnivore|grass|-|n|y|-|-|A cricket is an insect that chirps by rubbing its wings.
dragonfly|dragonflies|insect|6|nymph|-|-|carnivore|pond|y|n|y|-|-|A dragonfly is a fast insect with four clear wings.
cockroach|cockroaches|insect|6|nymph|intrusion|hiss|omnivore|dark places|-|n|y|-|-|A cockroach is a tough brown insect.
spider|spiders|arachnid|8|spiderling|cluster|-|carnivore|web|n|n|y|-|-|A spider has eight legs and spins webs.
scorpion|scorpions|arachnid|8|scorpling|bed|-|carnivore|desert|n|n|n|-|-|A scorpion has claws and a stinger on its tail.
tarantula|tarantulas|arachnid|8|spiderling|-|-|carnivore|burrow|n|n|y|-|-|A tarantula is a big hairy spider.
centipede|centipedes|myriapod|many|-|-|-|carnivore|soil|n|n|y|-|-|A centipede is a long animal with many legs.
mule|mules|mammal|4|foal|pack|bray|herbivore|farm|n|-|n|john|molly|A mule is the young of a male donkey and a female horse.
ferret|ferrets|mammal|4|kit|business|dook|carnivore|burrow|n|y|n|hob|jill|A ferret is a small playful animal with a long body.
guinea pig|guinea pigs|mammal|4|pup|-|squeak|herbivore|cage|n|-|n|boar|sow|A guinea pig is a small furry pet that squeaks.
porcupine|porcupines|mammal|4|porcupette|prickle|-|herbivore|forest|n|y|n|boar|sow|A porcupine is an animal covered in sharp quills.
lemur|lemurs|mammal|-|infant|conspiracy|-|omnivore|Madagascar forest|n|-|n|-|-|A lemur is an animal from Madagascar with a long striped tail.
meerkat|meerkats|mammal|4|pup|mob|chirp|omnivore|burrow|n|-|n|-|-|A meerkat is a small African animal that stands up to keep watch.
hare|hares|mammal|4|leveret|drove|-|herbivore|form|n|-|n|jack|jill|A hare is like a big rabbit with longer ears and legs.
coyote|coyotes|mammal|4|pup|pack|howl|omnivore|den|n|-|n|-|-|A coyote is a wild dog of North America.
gazelle|gazelles|mammal|4|fawn|herd|-|herbivore|savanna|n|-|n|-|-|A gazelle is a fast, graceful antelope.
antelope|antelopes|mammal|4|calf|herd|-|herbivore|grassland|n|-|n|buck|doe|An antelope is a fast animal with horns that lives in Africa and Asia.
yak|yaks|mammal|4|calf|herd|grunt|herbivore|mountains|n|-|n|bull|cow|A yak is a hairy wild ox from the Himalayas.
lynx|lynxes|mammal|4|kitten|-|-|carnivore|forest|n|-|n|-|-|A lynx is a wild cat with tufts on its ears and a short tail.
puma|pumas|mammal|4|cub|-|scream|carnivore|mountains|n|-|n|-|-|A puma, also called a cougar or mountain lion, is a big American cat.
panther|panthers|mammal|4|cub|-|roar|carnivore|forest|n|-|n|-|-|A black panther is a leopard or jaguar with black fur.
warthog|warthogs|mammal|4|piglet|sounder|grunt|omnivore|savanna|n|-|n|boar|sow|A warthog is a wild African pig with tusks.
mongoose|mongooses|mammal|4|pup|band|-|carnivore|burrow|n|-|n|-|-|A mongoose is a small brave animal that can fight snakes.
hen|hens|bird|2|chick|brood|cluck|omnivore|coop|-|n|y|-|-|A hen is a female chicken.
rooster|roosters|bird|2|chick|-|cock-a-doodle-doo|omnivore|coop|-|n|-|-|-|A rooster is a male chicken that crows in the morning.
magpie|magpies|bird|2|chick|-|chatter|omnivore|nest|y|n|y|-|-|A magpie is a black and white bird that likes shiny things.
toucan|toucans|bird|2|chick|-|croak|omnivore|rainforest|y|n|y|-|-|A toucan is a bird with a huge colourful beak.
puffin|puffins|bird|2|puffling|colony|growl|carnivore|sea cliffs|y|y|y|-|-|A puffin is a sea bird with a colourful beak.
squirrel monkey|-|-|-|-|-|-|-|-|-|-|-|-|-|-
"""
FIELDS = ["name", "plural", "class", "legs", "baby", "group", "sound", "diet", "home",
          "can_fly", "can_swim", "lays_eggs", "male", "female", "description"]
out = []
for line in A.strip().splitlines():
    v = line.split("|")
    assert len(v) == 15, line
    if v[1] == "-":
        continue
    d = {}
    for k, x in zip(FIELDS, v):
        if x == "-":
            continue
        if k in ("can_fly", "can_swim", "lays_eggs"):
            x = x == "y"
        elif k == "legs" and x.isdigit():
            x = int(x)
        d[k] = x
    out.append(d)
from common import deep_us
out = deep_us(out)
json.dump(out, open(OUT + "/animals.json", "w"), indent=1)
print(len(out))
