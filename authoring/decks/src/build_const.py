import re
LV=[(r'final confrontation|^finals',6,2),(r'final four|final 4|semifinal|top 4|^r4\b',5,4),(r'top 8|quarterfinal|round of 8|top eight',4,8),(r'^day 3',4,None),(r'round of 16|top 16',3,16),(r'round of 32|top 32',2,32),(r'^day 2|days? 2/3',2,None),(r'round of 64|r64',1,64),(r'day 1|days 1|pod|round 1|heat',1,None)]
SIDEEV=re.compile(r'team|v-card|consolation|drops|holotable|side|wild card',re.I)
def level(s):
    for r,l,n in LV:
        if re.search(r,s or '',re.I):return l,n
    return 0,None
