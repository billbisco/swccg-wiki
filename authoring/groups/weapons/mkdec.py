import json
own='describes the weapon itself'
Y=lambda why:dict(count=True,why=why); N=lambda why:dict(count=False,why=why)
L={
'blaster':{
 'Assault Rifle':Y('lore: BlasTech model DLT-19 “heavy blaster rifle.” '+own+'; Decipher Glossary 2.0 (Blaster Scope) names it; GEMP and Players Committee data agree on blaster rifle'),
 'Echo Base Trooper Rifle':Y('lore: BlasTech A295 blaster rifle; '+own+'; GEMP and Players Committee data agree on blaster rifle'),
 'Surface Defense Cannon':Y("lore: BlasTech Ax-108 “Ground Buzzer” blaster cannon; "+own+'; GEMP agrees, Players Committee data has only cannon'),
 'Boosted TIE Cannon':N('lore: Enhanced TIE blaster cannon prototype. The words fit, but neither GEMP nor Players Committee data treats it as a blaster; open'),
 'Turbolaser Battery':N('lore: High-powered blasters. The words fit, but neither GEMP nor Players Committee data treats it as a blaster; open'),
 'Quad Laser Cannon':N('lore: Starship blaster, often slung in turret mounts. The words fit, but neither GEMP nor Players Committee data treats it as a blaster; open'),
 'Jedi Lightsaber':N('lore compares it with a blaster'), "Mace Windu's Lightsaber":N('lore compares it with a blaster'),
 'Bowcaster':N('lore: its quarrels look like blaster bolts'),
 "4-LOM's Concussion Rifle":N('lore compares it with another weapon, the E-11 Blaster Rifle; the Glossary lets a Blaster Scope deploy on it because its own game text says so; Players Committee data calls it a blaster rifle, GEMP only a rifle'),
 "IG-88's Neural Inhibitor":N('lore: often mistaken for a blaster rifle')},
'lightsaber':{"Luke's Blaster Pistol":N('lore names his father\'s lightsaber'),"Aurra Sing's Blaster Rifle":N('lore names an opponent\'s lightsaber')},
'cannon':{
 'Golan Laser Battery':Y('lore: capped by one or more rotating turret-mounted laser cannons; GEMP and Players Committee data agree'),
 'Probe Droid Laser':Y('lore: can be equipped with a laser cannon, which is this weapon; GEMP and Players Committee data agree')},
'laser cannon':{
 'Golan Laser Battery':Y('lore: capped by one or more rotating turret-mounted laser cannons; GEMP and Players Committee data agree'),
 'Probe Droid Laser':Y('lore: can be equipped with a laser cannon, which is this weapon; GEMP and Players Committee data agree'),
 'AT-AT Cannon':Y('lore: Laser cannons mounted on the head of an Imperial walker; Players Committee data agrees, GEMP has only AT-AT cannon'),
 'STAP Blaster Cannons':Y('lore: STAP laser cannons; GEMP and Players Committee data agree')},
'DH-17 blaster':{'Imperial Blaster':Y('lore: A BlasTech DH-17 blaster pistol; GEMP and Players Committee data agree')}}
L['blaster rifle']={k:L['blaster'][k] for k in ('Assault Rifle','Echo Base Trooper Rifle',"4-LOM's Concussion Rifle","IG-88's Neural Inhibitor")}
L['rifle']={"IG-88's Neural Inhibitor":N('lore: often mistaken for a blaster rifle')}
D=dict(lore=L,ruling={'lightsaber':{'Darksaber':'the Players Committee, which made the card, lists it as a lightsaber in its card data'}},
 subtype={"Galen's Lightsaber, Vader's Gift":'Character weapon (it deploys on Galen); the page and GEMP name no subtype'},
 long_range_not={'Concussion Grenade':'it is thrown to a site and names no target there; it hits by destiny number'},
 dropped={
 'vibro-ax':'every card is titled Vibro-Ax, so the group would only repeat the title (permanent vibro-ax: Lando With Vibro-Ax)',
 'force pike':'one title, Force Pike','AT-AT cannon':'one title, AT-AT Cannon','laser cannon battery':'on Decipher\'s list, but one title, Laser Cannon Battery',
 'grenade':'named by a few cards (“except a grenade”), but Concussion Grenade is the only one; GEMP uses that title','ax':'no card refers to an ax as a group',
 'scout blaster':'one title, Scout Blaster','E-web blaster':'one title, E-web Blaster','darksaber':'one title, Darksaber','Booma':'one title, Booma',
 'proton bombs':'one title, Proton Bombs','torpedoes':'one card (That Thing\'s Operational) says torpedoes; all are proton torpedoes',
 'ion weapon':'the rulebooks describe ion weapons but no card names them; covered on the ion cannon page','pistol, carbine, laser, stick, spear':'no card refers to them as a group',
 'fusion generator':'named by the artillery rule, but one title, Portable Fusion Generator; Fusion Generator Supply Tanks supplies a generator and GEMP does not count it',
 'vaporator, hydroponics station':'cards name the exact cards Vaporator and Hydroponics Station; GEMP uses the titles','refinery':'named by Chyler, but one card family, Floating Refinery (its Tibanna Floating Refinery version is the only other title)','holocron':'one title, Jedi Holocron',
 'restraining bolt, binders, armor, backpack, utility belt, bionic hand':'cards name exact titles','character, starship, vehicle, artillery and automated weapon, Death Star weapon':'subtypes with their own pages'})
json.dump(D,open('groups_decisions.json','w'),indent=1,ensure_ascii=False)
