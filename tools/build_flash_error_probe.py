"""Prepare a temporary Flash callback diagnostic; does not install it."""
import os
import re
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT,'server/state/flash-as/'+(sys.argv[1] if len(sys.argv)>1 else 'battle')+'/scripts/lesta/utils/GameInfoHolder.as')
source = open(path,'rb').read()
edits = []
for match in re.finditer(r'(?:public|private|protected)\s+(?:static\s+)?function\s+(\w+)\([^\n]*\)[^\n]*\n\s*\{',source):
    name = match.group(1)
    if name=='GameInfoHolder':
        continue
    start,depth,end = match.end(),1,match.end()
    # These exported methods contain no literal unmatched braces.
    while depth:
        if source[end]=='{': depth += 1
        elif source[end]=='}': depth -= 1
        end += 1
    edits.append((end-1,'} catch(error:Error) { throw new Error("[QA AS] '+name+': "+error+" "+error.getStackTrace()); }\n'))
    edits.append((start,'\ntry {'))
for offset,value in sorted(edits,reverse=True):
    source = source[:offset]+value+source[offset:]
open(os.path.join(ROOT,'server/state/GameInfoHolder-probe.as'),'wb').write(source)
