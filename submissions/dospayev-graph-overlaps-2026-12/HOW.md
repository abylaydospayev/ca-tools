# Ten strength-three covering arrays

Construction: Projective covering perfect hash families with graph and shared-line overlaps between evaluation blocks after independent symbol permutations.

Built from: Singer CPHFs of Abylay Dospayev, Jack Yuan (CA_1369_3_285_7.txt) and the two-copy construction of Arhan Canli (Quantavane), as detailed below.

Program: Deterministic reconstruction from the parameters and algorithm below. All indices start at zero unless specified.

AI tools used: yes

## Sources

Base revision [efd8dbe](https://github.com/chrispbsmolen/ca-tools/tree/efd8dbef0db2ccf50285e8ea887910e1552c2a1a). Table and array attribution to Christopher Smolen and contributors, [ca-tools](https://doi.org/10.5281/zenodo.24168008), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include relabelling, overlap and, column deletion.

## Recipe

For q=8,9,16 encode coefficients in ascending degree as base-p digits, constant term least significant. The respective field moduli are X^3+X+1, X^2+2X+2 and X^4+X+1. Use residue arithmetic for prime q.

For the Singer parameters below, form P(e) from the coefficients of w^e in the basis (1,w,w^2), where w^3 = a[0]+a[1]w+a[2]w^2. Divide by the last nonzero coefficient. Read exponents modulo V=q^2+q+1. In block i the column vector h at orbit o, position x is P(m[i] d x + c[i][o]). Concatenate orbits in order with x from 0 to V/d-1. Apply any indicated column deletions before relabelling.

For q=7, take Jack Yuan's table/arrays/CA_1369_3_285_7.txt. Remove the initial zero row and divide the rest into four consecutive 342-row blocks. In each block, read rows 49, 7 and 1 (one-based) as the three coordinates of the column vectors. Normalize each vector by its last nonzero coordinate.

For q=16 use Arhan Canli's two-copy formula with a=[2,0,2]. Take exponent triples (x,-x,x) for x=0,...,272 followed by (x,91-x,91+x) for x=0,...,272, one exponent per block.

For q=8, use a=[2, 0, 1], d=1, m=[1, 57, 72, 36], c=[[0, 47, 16, 57, 6], [0, 2, 38, 25, 8], [0, 24, 2, 23, 49], [0, 72, 15, 15, 13]].

For q=9, use a=[3, 0, 3], d=1, m=[1, 18, 61, 9], c=[[0, 7, 90, 9, 12], [0, 19, 53, 9, 15], [0, 68, 38, 29, 75], [0, 76, 40, 2, 12]].

For q=19, use a=[2, 0, 4], d=3, m=[1, 109, 250], c=[[0, 94, 270, 245], [0, 228, 335, 166], [0, 124, 139, 59]].

## Overlap rule and proof

Delete the indicated original columns. In each block i enumerate inputs x in GF(q)^3 by increasing r = q^2 x0 + q x1 + x2 using the integer codes. Before relabelling, entry (i,r) in column j is x dot h[i,j] over the field. Each group below lists distinct rows [i,r] that will become identical. The groups are disjoint.

In each column separately, start with L[a]=a for each group index a and an empty dictionary D. Visit groups and members in the listed order. For each member let b be the pair (block index, entry). If b is in D, simultaneously replace every occurrence of L[a] in L by the current L[D[b]]. Then set D[b]=a in either case. Rank the surviving distinct labels in increasing order starting at zero. For every b in D map its entry in its block to the rank of L[D[b]]. Map remaining symbols in increasing order to unused outputs in increasing order within each block.

This works whenever the number of classes is at most q and no class contains two different symbols of one block in that column. These conditions also follow necessarily from any feasible permutations, since equalities propagate transitively and permutations are injective. Both conditions hold here. For four blocks the groups are edges of K4 or K4 minus an edge. For three blocks the groups identify corresponding inputs on lines, with all three origins identified.

Apply the permutations, then output rows in block and input order omitting all but the first member of each group. Every column triple has rank three in some block, hence realizes all symbol triples there before and after permutations. Each omitted row has a retained identical copy. Thus n blocks yield n q^3 minus the sum of (group size minus one) rows. Local verification checked the rank condition on every triple and the row identifications.

## Parameters

### CA(12256, 3, 470, 16)

Delete columns [1, 2, 16, 20, 21, 37, 38, 42, 56, 57, 59, 63, 81, 87, 94, 119, 139, 146, 148, 159, 172, 183, 185, 192, 212, 237, 244, 250, 268, 272, 274, 275, 276, 283, 293, 310, 315, 321, 328, 330, 341, 344, 351, 354, 367, 380, 385, 394, 402, 412, 420, 421, 423, 426, 427, 432, 435, 442, 450, 451, 454, 456, 457, 458, 475, 483, 485, 492, 497, 510, 517, 526, 533, 536, 541, 545].

Groups in order

    [[0, 0], [1, 0], [2, 0]]
    [[0, 256], [1, 3777], [2, 256]]
    [[0, 512], [1, 4018], [2, 512]]
    [[0, 768], [1, 371], [2, 768]]
    [[0, 1024], [1, 3412], [2, 1024]]
    [[0, 1280], [1, 917], [2, 1280]]
    [[0, 1536], [1, 742], [2, 1536]]
    [[0, 1792], [1, 3111], [2, 1792]]
    [[0, 2048], [1, 2472], [2, 2048]]
    [[0, 2304], [1, 1897], [2, 2304]]
    [[0, 2560], [1, 1562], [2, 2560]]
    [[0, 2816], [1, 2267], [2, 2816]]
    [[0, 3072], [1, 1276], [2, 3072]]
    [[0, 3328], [1, 2621], [2, 3328]]
    [[0, 3584], [1, 2894], [2, 3584]]
    [[0, 3840], [1, 1423], [2, 3840]]

### CA(12271, 3, 514, 16)

Delete columns [274, 275, 276, 293, 310, 315, 321, 330, 341, 344, 354, 394, 412, 421, 426, 432, 442, 450, 454, 456, 457, 458, 475, 485, 492, 497, 517, 526, 533, 536, 541, 545].

Groups in order

    [[0, 0], [1, 0], [2, 0]]
    [[0, 256], [2, 256]]
    [[0, 512], [2, 512]]
    [[0, 768], [2, 768]]
    [[0, 1024], [2, 1024]]
    [[0, 1280], [2, 1280]]
    [[0, 1536], [2, 1536]]
    [[0, 1792], [2, 1792]]
    [[0, 2048], [2, 2048]]
    [[0, 2304], [2, 2304]]
    [[0, 2560], [2, 2560]]
    [[0, 2816], [2, 2816]]
    [[0, 3072], [2, 3072]]
    [[0, 3328], [2, 3328]]
    [[0, 3584], [2, 3584]]
    [[0, 3840], [2, 3840]]

### CA(1366, 3, 272, 7)

Delete columns [15, 53, 81, 82, 87, 118, 125, 173, 189, 211, 212, 237, 270].

Groups in order

    [[0, 0], [1, 0]]
    [[0, 49], [2, 0]]
    [[0, 98], [3, 0]]
    [[1, 211], [2, 252]]
    [[1, 79], [3, 197]]
    [[2, 161], [3, 51]]

### CA(1367, 3, 277, 7)

Delete columns [2, 53, 82, 85, 118, 211, 238, 270].

Groups in order

    [[0, 0], [1, 0]]
    [[0, 49], [2, 0]]
    [[0, 98], [3, 0]]
    [[1, 183], [2, 71]]
    [[1, 211], [3, 197]]

### CA(2042, 3, 352, 8)

Delete columns [55, 68, 72, 87, 126, 144, 176, 186, 196, 198, 202, 271, 352].

Groups in order

    [[0, 0], [1, 0]]
    [[0, 64], [2, 0]]
    [[0, 128], [3, 0]]
    [[1, 89], [2, 233]]
    [[1, 178], [3, 17]]
    [[2, 394], [3, 34]]

### CA(2043, 3, 357, 8)

Delete columns [38, 68, 98, 130, 143, 187, 281, 321].

Groups in order

    [[0, 0], [3, 0]]
    [[0, 64], [1, 0]]
    [[0, 349], [2, 0]]
    [[3, 200], [1, 89]]
    [[3, 400], [2, 265]]

### CA(20539, 3, 449, 19)

Delete columns [0, 11, 14, 18, 19, 39, 81, 87, 89, 105, 107, 108, 121, 127, 138, 174, 180, 183, 187, 211, 215, 220, 224, 230, 231, 242, 262, 271, 275, 291, 292, 295, 310, 317, 343, 348, 352, 360, 375, 380, 381, 389, 398, 409, 410, 411, 413, 424, 427, 439, 444, 451, 453, 454, 461, 472, 479, 500, 506].

Groups in order

    [[0, 0], [1, 0], [2, 0]]
    [[0, 19], [1, 229], [2, 2015]]
    [[0, 38], [1, 97], [2, 3669]]
    [[0, 57], [1, 326], [2, 5684]]
    [[0, 76], [1, 194], [2, 479]]
    [[0, 95], [1, 62], [2, 2494]]
    [[0, 114], [1, 291], [2, 4148]]
    [[0, 133], [1, 159], [2, 5802]]
    [[0, 152], [1, 27], [2, 958]]
    [[0, 171], [1, 256], [2, 2612]]
    [[0, 190], [1, 124], [2, 4627]]
    [[0, 209], [1, 353], [2, 6281]]
    [[0, 228], [1, 221], [2, 1437]]
    [[0, 247], [1, 89], [2, 3091]]
    [[0, 266], [1, 318], [2, 4745]]
    [[0, 285], [1, 186], [2, 6760]]
    [[0, 304], [1, 54], [2, 1555]]
    [[0, 323], [1, 283], [2, 3570]]
    [[0, 342], [1, 151], [2, 5224]]

### CA(20557, 3, 472, 19)

Delete columns [19, 107, 108, 121, 127, 138, 174, 180, 183, 187, 211, 224, 230, 262, 271, 291, 295, 310, 317, 343, 348, 352, 360, 375, 381, 389, 409, 413, 439, 444, 451, 454, 461, 472, 479, 500].

Groups in order

    [[0, 0], [1, 0], [2, 0]]
    [[0, 19], [1, 229]]
    [[0, 38], [1, 97]]
    [[0, 57], [1, 326]]
    [[0, 76], [1, 194]]
    [[0, 95], [1, 62]]
    [[0, 114], [1, 291]]
    [[0, 133], [1, 159]]
    [[0, 152], [1, 27]]
    [[0, 171], [1, 256]]
    [[0, 190], [1, 124]]
    [[0, 209], [1, 353]]
    [[0, 228], [1, 221]]
    [[0, 247], [1, 89]]
    [[0, 266], [1, 318]]
    [[0, 285], [1, 186]]
    [[0, 304], [1, 54]]
    [[0, 323], [1, 283]]
    [[0, 342], [1, 151]]

### CA(2910, 3, 442, 9)

Delete columns [44, 56, 162, 171, 215, 224, 227, 237, 241, 301, 399, 436, 444].

Groups in order

    [[0, 0], [1, 0]]
    [[0, 81], [2, 0]]
    [[0, 162], [3, 0]]
    [[1, 235], [2, 541]]
    [[1, 119], [3, 55]]
    [[2, 272], [3, 29]]

### CA(2911, 3, 448, 9)

Delete columns [84, 128, 195, 286, 351, 356, 368].

Groups in order

    [[0, 0], [2, 0]]
    [[0, 81], [1, 0]]
    [[0, 164], [3, 0]]
    [[2, 451], [1, 415]]
    [[2, 430], [3, 397]]
