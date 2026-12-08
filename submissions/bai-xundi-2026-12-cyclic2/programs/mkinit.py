"""mkinit.py - a start for the search without complements: the words of a complement-closed array and their
complements, less the last one.  usage: python3 mkinit.py WORDS > INIT"""
import sys
W = [l.split() for l in open(sys.argv[1]) if l.strip()]
C = [['1' if b == '0' else '0' for b in w] for w in W]
for w in (W + C)[:-1]:
    print(' '.join(w))
