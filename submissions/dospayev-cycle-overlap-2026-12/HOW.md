# Eight strength-three covering arrays

Construction: Projective covering perfect hash families with cyclic overlaps between evaluation blocks after independent symbol permutations.

Built from: Singer CPHFs of Abylay Dospayev, Jack Yuan (CA_1369_3_285_7.txt) and the two-copy construction of Arhan Canli (Quantavane), as detailed below.

Program: Deterministic reconstruction from the parameters and algorithm below. All indices start at zero unless specified.

AI tools used: yes

## Sources

Base revision [efd8dbe](https://github.com/chrispbsmolen/ca-tools/tree/efd8dbef0db2ccf50285e8ea887910e1552c2a1a). Table and array attribution to Christopher Smolen and contributors, [ca-tools](https://doi.org/10.5281/zenodo.24168008), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include relabelling, overlap and, for q=5 and 16, column deletion.

## Recipe

For q=8,9,16 encode coefficients in ascending degree as base-p digits, constant term least significant. The respective field moduli are X^3+X+1, X^2+2X+2 and X^4+X+1. Use residue arithmetic for prime q.

For the Singer parameters below, form P(e) from the coefficients of w^e in the basis (1,w,w^2), where w^3 = a[0]+a[1]w+a[2]w^2. Divide by the last nonzero coefficient. Read exponents modulo V=q^2+q+1. In block i the column vector h at orbit o, position x is P(m[i] d x + c[i][o]). Concatenate orbits in order with x from 0 to V/d-1. Apply any indicated column deletions before relabelling.

For each block i use the listed nonzero input u[i]. In each column independently compute z[i] = u[i] dot h[i]. Start labels L=[0,...,n-1]. In increasing order of i with z[i]=0 replace every occurrence of L[i] by L[i-1] (cyclic indices, simultaneous replacement for each i). No column has exactly n-1 zeros, so the endpoints i-1 and i have different labels whenever z[i] is nonzero.

In each block and column start a fresh identity permutation. Swap the output at input 0 with the output currently equal to L[i-1], then swap the output at input z[i] with the output currently equal to L[i]. Output the permuted values of x dot h[i] for nonzero x in GF(q)^3 in lexicographic order of integer codes, block by block.

Every triple of columns has rank three in some block. With all inputs that block covers every triple of symbols, even after relabelling. The omitted zero input of block i gives exactly the retained row of input u[i-1] in the preceding block. This gives n(q^3-1) rows. The local checks cover the rank condition on every triple, the per-column permutations and the presence of each omitted row.


## CA(12285, 3, 544, 16)

Arhan Canli (Quantavane), two-copy projective construction for 546 columns, implemented from the formula in the table. Use a=[2,0,2]. For x=0,...,272 use exponents (x,-x,x) across the three blocks in the first copy and (x,91-x,91+x) in the second. Delete columns 272 and 458.

    u=[[1, 0, 0], [0, 1, 0], [1, 9, 1]]

## CA(1368, 3, 285, 7)

Jack Yuan, table/arrays/CA_1369_3_285_7.txt (ca-tools, CC BY 4.0). Skip the initial zero row. Divide the rest into four consecutive blocks of 342 rows. Within each block take rows 49, 7 and 1 (one-based within the block) as the three coordinate rows. Divide each column vector by its last nonzero entry.

    u=[[6, 2, 1], [3, 1, 0], [6, 4, 1], [2, 3, 1]]

## CA(2044, 3, 365, 8)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md.

    a=[2, 0, 1] d=1 m=[1, 57, 72, 36]
    c=[[0, 47, 16, 57, 6], [0, 2, 38, 25, 8], [0, 24, 2, 23, 49], [0, 72, 15, 15, 13]]

    u=[[3, 1, 1], [1, 4, 1], [5, 4, 1], [4, 3, 1]]

## CA(20574, 3, 508, 19)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md.

    a=[2, 0, 4] d=3 m=[1, 247, 83]
    c=[[0, 77, 87, 25], [0, 50, 56, 25], [0, 203, 7, 173]]

    u=[[1, 0, 0], [1, 0, 0], [13, 12, 1]]

## CA(2912, 3, 455, 9)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md.

    a=[3, 0, 3] d=1 m=[1, 18, 61, 9]
    c=[[0, 7, 90, 9, 12], [0, 19, 53, 9, 15], [0, 68, 38, 29, 75], [0, 76, 40, 2, 12]]

    u=[[7, 0, 1], [6, 6, 1], [5, 8, 1], [1, 0, 0]]

## CA(372, 3, 61, 5)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md. Delete column 48.

    a=[2, 0, 1] d=1 m=[1, 3, 4]
    c=[[0, 0], [0, 4], [0, 20]]

    u=[[1, 0, 0], [0, 1, 0], [4, 1, 0]]

## CA(6588, 3, 244, 13)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md.

    a=[2, 0, 1] d=3 m=[1, 79, 172]
    c=[[0, 5, 6, 52], [0, 174, 100, 53], [0, 31, 25, 131]]

    u=[[1, 0, 0], [2, 0, 1], [11, 5, 1]]

## CA(8784, 3, 915, 13)

Abylay Dospayev, Singer CPHF generated directly from the parameters in HOW.md.

    a=[2, 0, 1] d=1 m=[1, 13, 1, 170]
    c=[[0, 95, 163, 20, 16], [0, 38, 153, 18, 9], [0, 71, 165, 166, 35], [0, 69, 90, 3, 100]]

    u=[[1, 10, 1], [12, 4, 1], [10, 0, 1], [7, 1, 0]]
