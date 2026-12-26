"""Class file reader: declared members and used references (owner, kind, name, descriptor, static)."""
import struct
def cp_parse(b):
    n=struct.unpack('>H',b[8:10])[0]; cp=[None]*n; i=1; p=10
    while i<n:
        t=b[p]
        if t==1:
            l=struct.unpack('>H',b[p+1:p+3])[0]; cp[i]=(1,b[p+3:p+3+l].decode('latin1')); p+=3+l
        elif t in(3,4): cp[i]=(t,b[p+1:p+5]); p+=5
        elif t in(5,6): cp[i]=(t,b[p+1:p+9]); p+=9; i+=1
        elif t in(7,8,16,19,20): cp[i]=(t,struct.unpack('>H',b[p+1:p+3])[0]); p+=3
        elif t in(9,10,11,12,17,18): cp[i]=(t,)+struct.unpack('>HH',b[p+1:p+5]); p+=5
        elif t==15: cp[i]=(t,b[p+1],struct.unpack('>H',b[p+2:p+4])[0]); p+=4
        else: raise ValueError(t)
        i+=1
    return cp,p
one=set([0x10,0x12,0xbc]+list(range(0x15,0x1a))+list(range(0x36,0x3b))+[0xa9])
two=set([0x11,0x13,0x14,0x84]+list(range(0x99,0xa9))+[0xb2,0xb3,0xb4,0xb5,0xb6,0xb7,0xb8,0xbb,0xbd,0xc0,0xc1,0xc6,0xc7])
def ops(c):
    i=0
    while i<len(c):
        o=c[i]
        if o==0xaa:
            j=(i+4)&~3; lo,hi=struct.unpack('>ii',c[j+4:j+12]); n=j+12+4*(hi-lo+1)
        elif o==0xab:
            j=(i+4)&~3; k=struct.unpack('>i',c[j+4:j+8])[0]; n=j+8+8*k
        elif o==0xc4: n=i+(6 if c[i+1]==0x84 else 4)
        elif o in one: n=i+2
        elif o in two: n=i+3
        elif o==0xc5: n=i+4
        elif o in(0xb9,0xba,0xc8,0xc9): n=i+5
        else: n=i+1
        yield o,c[i+1:n]; i=n
def info(b):
    cp,p=cp_parse(b)
    u=lambda i:cp[i][1]; cls=lambda i:u(cp[i][1])
    acc,this,sup,ni=struct.unpack('>HHHH',b[p:p+8]); p+=8
    ifs=[cls(struct.unpack('>H',b[p+2*k:p+2*k+2])[0]) for k in range(ni)]; p+=2*ni
    refs=set(); members=[]
    for kind in 'FM':
        n=struct.unpack('>H',b[p:p+2])[0]; p+=2
        for _ in range(n):
            a,nm,ds,na=struct.unpack('>HHHH',b[p:p+8]); p+=8
            members.append((kind,a,u(nm),u(ds)))
            for _ in range(na):
                an,al=struct.unpack('>HI',b[p:p+6]); d=b[p+6:p+6+al]; p+=6+al
                if u(an)=='Code':
                    cl=struct.unpack('>I',d[4:8])[0]
                    for o,arg in ops(d[8:8+cl]):
                        if 0xb2<=o<=0xb9:
                            r=cp[struct.unpack('>H',arg[:2])[0]]; nt=cp[r[2]]
                            refs.add((cls(r[1]),'F' if o<0xb6 else ('I' if r[0]==11 else 'M'),u(nt[1]),u(nt[2]),o in(0xb2,0xb3,0xb8)))
                        elif o in(0xbb,0xbd,0xc0,0xc1,0xc5): refs.add((cls(struct.unpack('>H',arg[:2])[0]),'T','','',False))
    return dict(name=cls(this),access=acc,super=cls(sup) if sup else None,interfaces=ifs,members=members,refs=refs)
