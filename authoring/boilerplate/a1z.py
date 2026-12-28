import re
def transform(title,t):
    t=re.sub(r'(The card-size GIF of the same image) was uploaded (\d)',r'\1 followed on \2',t)
    t=re.sub(r'; the card-size image cited next is a later copy of the same image \(a version is dated by its first publication in any format; ALT-PNG, 13 Nov 2026\)','; the card-size image is a later copy of the same image',t)
    return re.sub(r' ?\((?:a version is dated by its first publication in any format; )?ALT-PNG, \d+ Nov 2026\)','',t)
