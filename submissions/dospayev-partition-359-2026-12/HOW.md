# CA(359; 3, 287, 4)

Construction: Group partition by simulated annealing with conflict graph coloring to cover missing pairs. The search penalizes large cliques centered on a single column.
Built from: Piyush Kumar's table/arrays/CA_344_3_286_4.txt, based on his table/arrays/CA_304_3_256_4.txt.
Program: Run the Python 3 recipe below from the repository root. The exact labels and additional rows are included, so no stochastic search is needed for reproduction.
AI tools used: yes

Kumar's starting array uses Giovanni Arangio's additive-map approach. See submissions/kumar-2026-12-extensions/HOW.md for details and prior block-constant methods by Yang Yu and Matt Van Horn. The conflict coloring approach also appears in Duan, Lei, Yu, Kacker and Kuhn, Improving IPOG's Vertical Growth Based on a Graph Coloring Scheme.

I kept all 344 rows in their original order and assigned one symbol to each group of four consecutive rows. The new column is constant within a group. All pairs touching the first 256 columns are covered within each symbol class. Among the last 30 old columns, two missing ordered pairs conflict if they assign different symbols to a shared column. Each color of this graph gives one additional row. Every pair of old columns now contains all 16 symbol pairs in each class, providing every word in every triple involving the new column. The remaining triples are inherited.

~~~python
from pathlib import Path
A = [list(map(int,r.split())) for r in Path('table/arrays/CA_344_3_286_4.txt').read_text().splitlines()]
labels = '11221231032000012022011030103230133102221120331122023233313313110010302031223210030302'
repairs = ['2302031333112200101010203000000', '1221312303200001120033100010110', '0001101033211203010030001000120', '0111032110303220030321313313331', '0002220020000312113030220032201', '2303012202033100120321231031221', '3110222211201200310012022003201', '0101023000202321130222321300132', '3013132213000331201102111320012', '1200230103231003102200011203012', '0121020313002310201330032132002', '1103102223112001030001230022303', '0330133200001031322332300333313', '3103103322321303323102112020133', '0101100030303000300110020313203']
B = [r + [int(labels[i//4])] for i,r in enumerate(A)]
B += [[0]*256 + list(map(int,r)) for r in repairs]
assert len(B)==359 and all(len(r)==287 for r in B)
Path('CA_359_3_287_4.txt').write_bytes(''.join(' '.join(map(str,r))+'\n' for r in B).encode())
~~~
