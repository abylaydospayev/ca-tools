# CA(3117, 4, 78, 5) from five projective blocks

Construction: Graph overlaps of five linear evaluation blocks. Relabel symbols independently in each block and column, then remove eight duplicate rows from the 3125-row expansion.

Built from: Jack Yuan, table/arrays/CA_3121_4_78_5.txt in ca-tools, source submission #292. SHA-256 71768bf866701b752d436a1d7a79d8ca35d1607c1df80e217c19ecbf00afd9a6. Christopher Smolen and contributors, [ca-tools](https://doi.org/10.5281/zenodo.24168008), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The derivative is released under the same licence.

Program: Deterministic reconstruction below. The directions were selected by searching for disjoint zero sets on the specified edges. The listed values suffice to reproduce the array.

AI tools used: yes

## Recipe

Discard the leading zero row of Yuan's file. Split the rest into five consecutive blocks of 624 rows. In each take rows 125, 25, 5, 1 (one-based) as the four coordinate rows of H. Over GF(5), output xH for all 625 inputs x in lexicographic order, including zero, subject to the permutations and omissions below.

Number blocks 0 through 4. The ordered edges are 01, 02, 04, 13, 14, 23, 24, 34. The directions in block order are (0,1,4,1), (1,0,4,1), (2,3,1,1), (2,3,4,1), (2,3,1,0). In each block restrict the ordered list to incident edges. Position r starting at zero designates input r times the direction.

For each column independently let S list the blocks where the direction evaluates to zero, in ascending order. Let R list the other blocks in ascending order. No two members of S are adjacent. Give an edge touching S the zero-based position of that endpoint in S. For an edge with both endpoints in R, take the sum of their zero-based positions modulo the length of R, then add the length of S.

Within each block send the entry of each designated input to the corresponding edge color. At a block in S all designated entries have the same color. Elsewhere they are distinct and the colors are distinct. Map unused inputs in increasing order to unused colors in increasing order. Then for every edge omit the designated row at the higher numbered endpoint. Output the remaining rows in block and input order.

Every triple of operations (expanding the original linear blocks, relabelling, and dropping identical copies) preserves strength four. An independent check of the final file found all 625 words on each of the 1,426,425 four-sets of columns.
