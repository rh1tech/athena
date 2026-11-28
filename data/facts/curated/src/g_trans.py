import json, sys
OUT = sys.argv[1]
# english|french|german|spanish|italian  (accents folded to ASCII; German nouns capitalised)
T = """hello|bonjour|hallo|hola|ciao
goodbye|au revoir|auf Wiedersehen|adios|arrivederci
bye|salut|tschuss|adios|ciao
good morning|bonjour|guten Morgen|buenos dias|buongiorno
good evening|bonsoir|guten Abend|buenas tardes|buonasera
good night|bonne nuit|gute Nacht|buenas noches|buonanotte
please|s'il vous plait|bitte|por favor|per favore
thank you|merci|danke|gracias|grazie
thank you very much|merci beaucoup|vielen Dank|muchas gracias|grazie mille
you're welcome|de rien|bitte schon|de nada|prego
yes|oui|ja|si|si
no|non|nein|no|no
sorry|desole|Entschuldigung|lo siento|scusa
excuse me|excusez-moi|Entschuldigung|perdon|mi scusi
how are you|comment allez-vous|wie geht es dir|como estas|come stai
i love you|je t'aime|ich liebe dich|te quiero|ti amo
what is your name|comment vous appelez-vous|wie heisst du|como te llamas|come ti chiami
my name is|je m'appelle|ich heisse|me llamo|mi chiamo
cheers|sante|prost|salud|salute
happy birthday|joyeux anniversaire|alles Gute zum Geburtstag|feliz cumpleanos|buon compleanno
merry christmas|joyeux Noel|frohe Weihnachten|feliz Navidad|buon Natale
one|un|eins|uno|uno
two|deux|zwei|dos|due
three|trois|drei|tres|tre
four|quatre|vier|cuatro|quattro
five|cinq|funf|cinco|cinque
six|six|sechs|seis|sei
seven|sept|sieben|siete|sette
eight|huit|acht|ocho|otto
nine|neuf|neun|nueve|nove
ten|dix|zehn|diez|dieci
eleven|onze|elf|once|undici
twelve|douze|zwolf|doce|dodici
twenty|vingt|zwanzig|veinte|venti
hundred|cent|hundert|cien|cento
thousand|mille|tausend|mil|mille
zero|zero|null|cero|zero
dog|chien|Hund|perro|cane
cat|chat|Katze|gato|gatto
horse|cheval|Pferd|caballo|cavallo
cow|vache|Kuh|vaca|mucca
pig|cochon|Schwein|cerdo|maiale
bird|oiseau|Vogel|pajaro|uccello
fish|poisson|Fisch|pez|pesce
mouse|souris|Maus|raton|topo
rabbit|lapin|Kaninchen|conejo|coniglio
bear|ours|Bar|oso|orso
lion|lion|Lowe|leon|leone
sheep|mouton|Schaf|oveja|pecora
chicken|poulet|Huhn|pollo|pollo
duck|canard|Ente|pato|anatra
frog|grenouille|Frosch|rana|rana
snake|serpent|Schlange|serpiente|serpente
wolf|loup|Wolf|lobo|lupo
fox|renard|Fuchs|zorro|volpe
elephant|elephant|Elefant|elefante|elefante
monkey|singe|Affe|mono|scimmia
red|rouge|rot|rojo|rosso
blue|bleu|blau|azul|blu
green|vert|grun|verde|verde
yellow|jaune|gelb|amarillo|giallo
black|noir|schwarz|negro|nero
white|blanc|weiss|blanco|bianco
orange|orange|orange|naranja|arancione
pink|rose|rosa|rosa|rosa
brown|marron|braun|marron|marrone
gray|gris|grau|gris|grigio
purple|violet|lila|morado|viola
water|eau|Wasser|agua|acqua
bread|pain|Brot|pan|pane
milk|lait|Milch|leche|latte
cheese|fromage|Kase|queso|formaggio
apple|pomme|Apfel|manzana|mela
egg|oeuf|Ei|huevo|uovo
meat|viande|Fleisch|carne|carne
wine|vin|Wein|vino|vino
beer|biere|Bier|cerveza|birra
coffee|cafe|Kaffee|cafe|caffe
tea|the|Tee|te|te
sugar|sucre|Zucker|azucar|zucchero
salt|sel|Salz|sal|sale
butter|beurre|Butter|mantequilla|burro
soup|soupe|Suppe|sopa|zuppa
rice|riz|Reis|arroz|riso
potato|pomme de terre|Kartoffel|patata|patata
tomato|tomate|Tomate|tomate|pomodoro
banana|banane|Banane|platano|banana
strawberry|fraise|Erdbeere|fresa|fragola
cake|gateau|Kuchen|pastel|torta
chocolate|chocolat|Schokolade|chocolate|cioccolato
house|maison|Haus|casa|casa
school|ecole|Schule|escuela|scuola
book|livre|Buch|libro|libro
table|table|Tisch|mesa|tavolo
chair|chaise|Stuhl|silla|sedia
door|porte|Tur|puerta|porta
window|fenetre|Fenster|ventana|finestra
bed|lit|Bett|cama|letto
car|voiture|Auto|coche|macchina
train|train|Zug|tren|treno
bicycle|velo|Fahrrad|bicicleta|bicicletta
boat|bateau|Boot|barco|barca
plane|avion|Flugzeug|avion|aereo
street|rue|Strasse|calle|strada
city|ville|Stadt|ciudad|citta
country|pays|Land|pais|paese
sea|mer|Meer|mar|mare
mountain|montagne|Berg|montana|montagna
river|riviere|Fluss|rio|fiume
tree|arbre|Baum|arbol|albero
flower|fleur|Blume|flor|fiore
sun|soleil|Sonne|sol|sole
moon|lune|Mond|luna|luna
star|etoile|Stern|estrella|stella
sky|ciel|Himmel|cielo|cielo
rain|pluie|Regen|lluvia|pioggia
snow|neige|Schnee|nieve|neve
wind|vent|Wind|viento|vento
fire|feu|Feuer|fuego|fuoco
earth|terre|Erde|tierra|terra
day|jour|Tag|dia|giorno
night|nuit|Nacht|noche|notte
morning|matin|Morgen|manana|mattina
evening|soir|Abend|tarde|sera
week|semaine|Woche|semana|settimana
month|mois|Monat|mes|mese
year|an|Jahr|ano|anno
today|aujourd'hui|heute|hoy|oggi
tomorrow|demain|morgen|manana|domani
yesterday|hier|gestern|ayer|ieri
now|maintenant|jetzt|ahora|adesso
time|temps|Zeit|tiempo|tempo
monday|lundi|Montag|lunes|lunedi
tuesday|mardi|Dienstag|martes|martedi
wednesday|mercredi|Mittwoch|miercoles|mercoledi
thursday|jeudi|Donnerstag|jueves|giovedi
friday|vendredi|Freitag|viernes|venerdi
saturday|samedi|Samstag|sabado|sabato
sunday|dimanche|Sonntag|domingo|domenica
january|janvier|Januar|enero|gennaio
february|fevrier|Februar|febrero|febbraio
march|mars|Marz|marzo|marzo
april|avril|April|abril|aprile
may|mai|Mai|mayo|maggio
june|juin|Juni|junio|giugno
july|juillet|Juli|julio|luglio
august|aout|August|agosto|agosto
september|septembre|September|septiembre|settembre
october|octobre|Oktober|octubre|ottobre
november|novembre|November|noviembre|novembre
december|decembre|Dezember|diciembre|dicembre
spring|printemps|Fruhling|primavera|primavera
summer|ete|Sommer|verano|estate
autumn|automne|Herbst|otono|autunno
winter|hiver|Winter|invierno|inverno
mother|mere|Mutter|madre|madre
father|pere|Vater|padre|padre
brother|frere|Bruder|hermano|fratello
sister|soeur|Schwester|hermana|sorella
son|fils|Sohn|hijo|figlio
daughter|fille|Tochter|hija|figlia
friend|ami|Freund|amigo|amico
man|homme|Mann|hombre|uomo
woman|femme|Frau|mujer|donna
child|enfant|Kind|nino|bambino
boy|garcon|Junge|chico|ragazzo
girl|fille|Madchen|chica|ragazza
baby|bebe|Baby|bebe|neonato
family|famille|Familie|familia|famiglia
head|tete|Kopf|cabeza|testa
hand|main|Hand|mano|mano
foot|pied|Fuss|pie|piede
eye|oeil|Auge|ojo|occhio
ear|oreille|Ohr|oreja|orecchio
nose|nez|Nase|nariz|naso
mouth|bouche|Mund|boca|bocca
heart|coeur|Herz|corazon|cuore
hair|cheveux|Haare|pelo|capelli
big|grand|gross|grande|grande
small|petit|klein|pequeno|piccolo
good|bon|gut|bueno|buono
bad|mauvais|schlecht|malo|cattivo
hot|chaud|heiss|caliente|caldo
cold|froid|kalt|frio|freddo
new|nouveau|neu|nuevo|nuovo
old|vieux|alt|viejo|vecchio
beautiful|beau|schon|bonito|bello
happy|heureux|glucklich|feliz|felice
sad|triste|traurig|triste|triste
fast|rapide|schnell|rapido|veloce
slow|lent|langsam|lento|lento
long|long|lang|largo|lungo
short|court|kurz|corto|corto
easy|facile|leicht|facil|facile
difficult|difficile|schwer|dificil|difficile
here|ici|hier|aqui|qui
there|la|dort|alli|li
left|gauche|links|izquierda|sinistra
right|droite|rechts|derecha|destra
up|en haut|oben|arriba|su
down|en bas|unten|abajo|giu
and|et|und|y|e
or|ou|oder|o|o
with|avec|mit|con|con
without|sans|ohne|sin|senza
very|tres|sehr|muy|molto
what|quoi|was|que|che cosa
who|qui|wer|quien|chi
where|ou|wo|donde|dove
when|quand|wann|cuando|quando
why|pourquoi|warum|por que|perche
how|comment|wie|como|come
i|je|ich|yo|io
you|tu|du|tu|tu
he|il|er|el|lui
she|elle|sie|ella|lei
we|nous|wir|nosotros|noi
they|ils|sie|ellos|loro
to eat|manger|essen|comer|mangiare
to drink|boire|trinken|beber|bere
to sleep|dormir|schlafen|dormir|dormire
to speak|parler|sprechen|hablar|parlare
to go|aller|gehen|ir|andare
to come|venir|kommen|venir|venire
to see|voir|sehen|ver|vedere
to have|avoir|haben|tener|avere
to be|etre|sein|ser|essere
to love|aimer|lieben|amar|amare
to read|lire|lesen|leer|leggere
to write|ecrire|schreiben|escribir|scrivere
to play|jouer|spielen|jugar|giocare
to run|courir|laufen|correr|correre
to sing|chanter|singen|cantar|cantare
to dance|danser|tanzen|bailar|ballare
to buy|acheter|kaufen|comprar|comprare
to know|savoir|wissen|saber|sapere
to work|travailler|arbeiten|trabajar|lavorare
to help|aider|helfen|ayudar|aiutare
money|argent|Geld|dinero|soldi
music|musique|Musik|musica|musica
love|amour|Liebe|amor|amore
peace|paix|Frieden|paz|pace
work|travail|Arbeit|trabajo|lavoro
shop|magasin|Geschaft|tienda|negozio
doctor|medecin|Arzt|medico|medico
teacher|professeur|Lehrer|profesor|insegnante
king|roi|Konig|rey|re
queen|reine|Konigin|reina|regina
computer|ordinateur|Computer|ordenador|computer
telephone|telephone|Telefon|telefono|telefono
key|cle|Schlussel|llave|chiave
ball|balle|Ball|pelota|palla
game|jeu|Spiel|juego|gioco
hospital|hopital|Krankenhaus|hospital|ospedale
church|eglise|Kirche|iglesia|chiesa
garden|jardin|Garten|jardin|giardino
kitchen|cuisine|Kuche|cocina|cucina
"""
out = []
for line in T.strip().splitlines():
    en, fr, de, es, it = line.split("|")
    t = {"en": en, "fr": fr, "de": de, "es": es, "it": it}
    # ASCII folding turns "ano" (year) and "cumpleanos" into a different, rude word
    if "ano" in es.split() or "cumpleanos" in es:
        del t["es"]
    out.append(t)
json.dump(out, open(OUT + "/translations.json", "w"), indent=1)
print(len(out))
