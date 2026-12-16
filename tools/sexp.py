# minimal s-expression parser / writer for KiCad files
import re
def parse(s):
    tok=re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')
    stack=[[]]
    for m in tok.finditer(s):
        t=m.group(0)
        if t=='(':
            stack.append([])
        elif t==')':
            x=stack.pop(); stack[-1].append(x)
        else:
            if t[0]=='"': t=Str(t[1:-1].replace('\\n','\n').replace('\\"','"').replace('\\\\','\\'))
            stack[-1].append(t)
    return stack[0]
class Str(str): pass
def dump(x,ind=0):
    if isinstance(x,list):
        if not x: return '()'
        simple=all(not isinstance(e,list) for e in x)
        if simple or len(x)<=3 and all(not isinstance(e,list) or len(str(e))<40 for e in x) and not any(isinstance(e,list) and any(isinstance(f,list) for f in e) for e in x):
            return '('+' '.join(dump(e) for e in x)+')'
        out='('+dump(x[0])
        for e in x[1:]:
            out+='\n'+'\t'*(ind+1)+dump(e,ind+1)
        return out+'\n'+'\t'*ind+')'
    if isinstance(x,Str): return '"'+x.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
    return str(x)
def find(x,key):
    return [e for e in x if isinstance(e,list) and e and e[0]==key]
def find1(x,key):
    r=find(x,key); return r[0] if r else None
_libcache={}
def lib(name):
    if name not in _libcache:
        _libcache[name]=parse(open(f'/usr/share/kicad/symbols/{name}.kicad_sym').read())[0]
    return _libcache[name]
def get_symbol(libname,sym):
    L=lib(libname)
    for e in find(L,'symbol'):
        if e[1]==sym: return e
    raise KeyError(sym)
def flatten_symbol(libname,sym):
    """return symbol with 'extends' resolved"""
    import copy
    s=copy.deepcopy(get_symbol(libname,sym))
    ext=find1(s,'extends')
    if ext:
        base=flatten_symbol(libname,ext[1])
        # take base, replace properties with derived ones
        props={p[1]:p for p in find(s,'property')}
        new=[ 'symbol', Str(sym)]
        for e in base[2:]:
            if isinstance(e,list) and e[0]=='property' and e[1] in props: new.append(props.pop(e[1]))
            elif isinstance(e,list) and e[0]=='symbol':
                e=copy.deepcopy(e); e[1]=Str(e[1].replace(ext[1],sym,1)); new.append(e)
            else: new.append(e)
        for p in props.values(): new.insert(len(find(new,'property'))+2,p)
        return new
    return s
def pins(symbol):
    """yield (number,name,x,y,angle,length,type,unit) for all pins"""
    out=[]
    for sub in find(symbol,'symbol'):
        m=re.search(r'_(\d+)_(\d+)$',sub[1]); unit=int(m.group(1))
        for p in find(sub,'pin'):
            at=find1(p,'at'); ln=find1(p,'length')
            out.append(dict(num=find1(p,'number')[1],name=find1(p,'name')[1],x=float(at[1]),y=float(at[2]),a=float(at[3]) if len(at)>3 else 0,type=p[1],unit=unit,hidden='hide' in [str(z) for z in p] or any(isinstance(z,list) and z[0]=='hide' for z in p)))
    return out
def prop(symbol,name):
    for p in find(symbol,'property'):
        if p[1]==name: return p[2]
