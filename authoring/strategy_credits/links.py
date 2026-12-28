"""Story #1756. transform() links the people credited in |strategy= on card pages (visible text unchanged)."""
import re
FR = re.compile(r'(\n\|strategy=)(.*?)(?=\n\|[a-z_0-9]+=|\n\}\}\s*(?:\n|$))', re.S)
# canonical page -> printed names (regular expressions), used only at the start of a byline
WHO = {
 'Carl Mike Hardy': [r"Carl ['\"]Mike['\"] Hardy", r'Mike Hardy'],
 'Tom Lischke': ['Tom Lischke'], 'I-Ming Chen': ['I-Ming Chen'],
 'Justin Pakes': ['Justin Pakes', r'Juz "Jedi Knight" Pakes', 'Jedi Knight'],
 'Martin Arlt': ['Martin Arlt'], 'Greg Keefer': [r'Gregg \(Ginsu\) Keefer', 'Gregg Keefer'],
 'Brian Kallenbach': ['Brian Kallenbach', 'Brain Kallenbach'], 'Nick Zube': ['Nick Zube'],
 'Joe Alread': ['Joe Alread'], 'Eric Olson': ['Eric Olson', 'Eric Olsen'], 'Royce Russell': ['Royce Russell'],
 'Michael Sharp': ['Michael Sharp'], 'James Van Fleet': [r'James A\.? Van Fleet', 'Jim Van Fleet'],
 'Johan de Jong': ['Johan de Jong'], 'Tom Landy': ['Tom Landy'], 'Ryan Werntz': ['Ryan Werntz'],
 'Doug Taylor': ['Doug Taylor'], 'Paul Evans': ['Paul Evans'], 'Jeff Weitkamp': ['Jeff Weitkamp'],
 'Tony Maravola': ['Tony Maravola'], 'Ankur Patel': ['Ankur Patel'], 'Brian Lee': ['Brian Lee'],
 'Andrew Kato': ['Andrew Kato'], 'Tim Lau': ['Tim Lau'], 'Joe Helfrich': ['Joe Helfrich'],
 'Phil Lichterman': ['Phil Lichterman'], 'Mike Guertin': ['Mike Guertin'], 'Ryan Lobrano': ['Ryan Lobrano'],
 'Nicholas Cai': ['Nicholas Cai'], 'Boone Adkins': ['Boone Adkins'], 'Charles Lund': ['Charles Lund'],
 'Guy Kargl': ['Guy Kargl'], 'Daniel Holmes': ['Dan Holmes'], 'Erik Petersen': [r'Erik A\. Petersen', 'Erik Peterson'],
 'Marc Longenecker': ['Marc Longenecker'], 'Tom Sokol': ['Tom Sokol'], 'James Kendrick': ['James Kendrick'],
 'Mike Watkins': ['Mike Watkins'], 'Sean Torrens': ['Sean Torrens'], 'Wes Brown': ['Wes Brown'],
 'Kevin LaPorte': ['Kevin LaPorte'], 'Fred Swartz': ['Fred Swartz'], 'Dennis Jeffris': ['Dennis Jeffris'],
 'Colin Brown': ['Colin Brown'], 'Edward Woodcock': ['Edward Woodcock'], 'Joshua Lynch': ['Joshua Lynch'],
 'Christian LaPointe': ['Chris Lapointe'], 'Rick Sollman': ['Rick Sollman'], 'Mark Schaffer': ['Mark Schaffer'],
 'Ted Sallis': ['Ted Sallis'], 'Preston Hunt': ['Preston Hunt'], 'Ian MacDonald': ['Ian MacDonald'],
 'Bart Karolczuk': ['Bart Karolczuk'], 'Keith Woodman': ['Keith Woodman'],
 'Ed Tostanoski': ['Edward Tostanoski', 'Ed Tostanoski'], 'David Detlefs': ['Dave Detlefs'],
 'Shelby Abercrombie': ['Shelby Abercrombie'], 'Andrew Parks': ['Andrew Parks'], 'Clint Prong': ['Clint Prong'],
 'Larry Hutson': ['Larry Hutson'], 'Dave Nanninga': [r'David A\. Nanninga'], 'Zafar Tejani': ['Zmanthe1st'],
}
ALT = sorted(((p, c) for c, ps in WHO.items() for p in ps), key=lambda x: -len(x[0]))
START = r'^(By:? (?:From: ?)?|)'          # a byline line starts with "By " or is the bare name
RULES = [(re.compile(START + '(' + p + r')(?=\s*(?:$|<ref|,|\(RED| \(with the assistance| 8/21/96| Lord Xcapobl| aka Lord| Decipher Intern))', re.M), c) for p, c in ALT]
# people named inside the text: (regex, canonical)
INLINE = [(re.compile(r'(?<=with the assistance of )(Craig Jones)(?=\))'), 'Craig Jones'),
          (re.compile(r'\b(Mark Tuttle)(?=, Decipher Netrep)'), 'Mark Tuttle')]

def link(c, printed):
    return '[[%s]]' % c if c == printed else '[[%s{{!}}%s]]' % (c, printed)

def strategy(s):
    for rx, c in RULES:
        s = rx.sub(lambda m: m.group(1) + link(c, m.group(2)), s)
    for rx, c in INLINE:
        s = rx.sub(lambda m: link(c, m.group(1)), s, count=1)
    # callsign wrongly linked to the starship card
    return s.replace('Keefer]], [[Gold 4]]', 'Keefer]], Gold 4')

def transform(title, text):
    if title == 'Jedi Knights Trading Card Game':
        return text.replace(' and Nick Zube. The credits thank', ' and [[Nick Zube]]. The credits thank')
    if '\n|strategy=' not in text:
        return text
    return FR.sub(lambda m: m.group(1) + strategy(m.group(2)), text)
