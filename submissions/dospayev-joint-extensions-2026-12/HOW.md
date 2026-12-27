# Four strength-three covering arrays

Construction: Extension of projective covering perfect hash families under prescribed row identifications.

Built from: Abylay Dospayev's Singer CPHFs used in ca-tools PR #411. The retained columns and row identifications are specified independently below.

Program: Custom Python and C++ search. The deterministic recipe below reproduces the files. Indices start at zero.

AI tools used: yes

## Sources

The table comparison uses ca-tools revision 306017d, Christopher Smolen and contributors, [ca-tools](https://doi.org/10.5281/zenodo.24168008), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These arrays use the author's own families with deletions, new projective columns and symbol permutations.

## Recipe

For q=8,9 encode coefficients in ascending degree as base-p digits, constant term least significant. The respective field moduli are X^3+X+1 and X^2+2X+2. Use residue arithmetic for q=19.

For the Singer parameters below, form P(e) from the coefficients of w^e in the basis (1,w,w^2), where w^3 = a[0]+a[1]w+a[2]w^2. Divide by the last nonzero coefficient. Read exponents modulo V=q^2+q+1. In block i the column vector h at orbit o, position x is P(m[i] d x + c[i][o]). Concatenate orbits in order with x from 0 to V/d-1. Apply any indicated column deletions before relabelling.

For q=8, use a=[2, 0, 1], d=1, m=[1, 57, 72, 36], c=[[0, 47, 16, 57, 6], [0, 2, 38, 25, 8], [0, 24, 2, 23, 49], [0, 72, 15, 15, 13]].

For q=9, use a=[3, 0, 3], d=1, m=[1, 18, 61, 9], c=[[0, 7, 90, 9, 12], [0, 19, 53, 9, 15], [0, 68, 38, 29, 75], [0, 76, 40, 2, 12]].

For q=19, use a=[2, 0, 4], d=3, m=[1, 109, 250], c=[[0, 94, 270, 245], [0, 228, 335, 166], [0, 124, 139, 59]].

For each proposed new column, consider every pair of retained columns. In each block the forbidden set for that pair is the line through the two points, or the entire plane if the points coincide. Reject a proposed column if for some pair its point is forbidden in every block. When extending sequentially, include previously added columns among the retained columns. This tests precisely the rank condition for triples containing the latest addition. Also require the symbol permutations below to exist.

## Overlap rule and proof

Delete the indicated original columns, preserve the order of the rest, then append the listed columns in order. Each appended column lists one coordinate vector per block in block order. In each block i enumerate inputs x in GF(q)^3 by increasing r = q^2 x0 + q x1 + x2 using the integer codes. Before relabelling, entry (i,r) in column j is x dot h[i,j] over the field. Each group below lists distinct rows [i,r] that will become identical. The groups are disjoint.

In each column separately, start with L[a]=a for each group index a and an empty dictionary D. Visit groups and members in the listed order. For each member let b be the pair (block index, entry). If b is in D, simultaneously replace every occurrence of L[a] in L by the current L[D[b]]. Then set D[b]=a in either case. Rank the surviving distinct labels in increasing order starting at zero. For every b in D map its entry in its block to the rank of L[D[b]]. Map remaining symbols in increasing order to unused outputs in increasing order within each block.

This works whenever the number of classes is at most q and no class contains two different symbols of one block in that column. These conditions also follow necessarily from any feasible permutations, since equalities propagate transitively and permutations are injective. Both conditions hold here. For four blocks the groups are edges of K4 or K4 minus an edge. For three blocks the groups identify corresponding inputs on lines, with all three origins identified.

Apply the permutations, then output rows in block and input order omitting all but the first member of each group. Every column triple has rank three in some block, hence realizes all symbol triples there before and after permutations. Each omitted row has a retained identical copy. Thus n blocks yield n q^3 minus the sum of (group size minus one) rows. Local verification checked the rank condition on every triple and the row identifications.

## Parameters

### CA(2042, 3, 353, 8)

Delete columns [55, 68, 72, 87, 126, 144, 176, 186, 196, 198, 202, 271, 352].

Append in order

    [[4, 7, 1], [3, 4, 1], [2, 7, 1], [2, 1, 1]]

Groups in order

    [[0, 0], [1, 0]]
    [[0, 64], [2, 0]]
    [[0, 128], [3, 0]]
    [[1, 89], [2, 233]]
    [[1, 178], [3, 17]]
    [[2, 394], [3, 34]]

### CA(2910, 3, 445, 9)

Delete columns [12, 128, 134, 167, 168, 177, 227, 265, 276, 318, 389, 396, 419].

Append in order

    [[8, 1, 0], [6, 4, 1], [7, 0, 1], [1, 4, 1]]
    [[6, 1, 1], [4, 1, 1], [3, 7, 1], [5, 4, 1]]
    [[4, 5, 1], [8, 1, 0], [1, 0, 1], [4, 8, 1]]

Groups in order

    [[0, 0], [1, 0]]
    [[0, 81], [2, 0]]
    [[0, 162], [3, 0]]
    [[1, 73], [2, 343]]
    [[1, 38], [3, 145]]
    [[2, 659], [3, 209]]

### CA(2911, 3, 450, 9)

Delete columns [18, 66, 80, 150, 227, 280, 402].

Append in order

    [[0, 2, 1], [3, 7, 1], [2, 6, 1], [3, 8, 1]]
    [[7, 8, 1], [8, 3, 1], [6, 8, 1], [4, 4, 1]]

Groups in order

    [[0, 0], [3, 0]]
    [[0, 81], [1, 0]]
    [[0, 334], [2, 0]]
    [[3, 90], [1, 172]]
    [[3, 622], [2, 703]]

### CA(20539, 3, 456, 19)

Delete columns [1, 19, 32, 37, 59, 107, 108, 121, 127, 138, 174, 180, 183, 187, 199, 210, 211, 224, 225, 230, 231, 245, 258, 262, 271, 278, 287, 291, 292, 295, 310, 317, 340, 343, 348, 352, 359, 360, 370, 371, 375, 381, 383, 386, 389, 390, 409, 413, 427, 439, 444, 451, 453, 454, 459, 461, 472, 477, 479, 500].

Append in order

    [[10, 12, 1], [2, 8, 1], [2, 2, 1]]
    [[10, 8, 1], [17, 8, 1], [12, 12, 1]]
    [[9, 9, 1], [10, 1, 0], [7, 0, 1]]
    [[8, 6, 1], [15, 13, 1], [14, 11, 1]]
    [[6, 2, 1], [0, 5, 1], [13, 0, 1]]
    [[4, 15, 1], [0, 2, 1], [3, 17, 1]]
    [[3, 8, 1], [4, 4, 1], [13, 18, 1]]
    [[1, 14, 1], [16, 4, 1], [10, 8, 1]]

Groups in order

    [[0, 0], [1, 0], [2, 0]]
    [[0, 19], [1, 229], [2, 96]]
    [[0, 38], [1, 97], [2, 192]]
    [[0, 57], [1, 326], [2, 288]]
    [[0, 76], [1, 194], [2, 23]]
    [[0, 95], [1, 62], [2, 119]]
    [[0, 114], [1, 291], [2, 215]]
    [[0, 133], [1, 159], [2, 311]]
    [[0, 152], [1, 27], [2, 46]]
    [[0, 171], [1, 256], [2, 142]]
    [[0, 190], [1, 124], [2, 238]]
    [[0, 209], [1, 353], [2, 334]]
    [[0, 228], [1, 221], [2, 69]]
    [[0, 247], [1, 89], [2, 165]]
    [[0, 266], [1, 318], [2, 261]]
    [[0, 285], [1, 186], [2, 357]]
    [[0, 304], [1, 54], [2, 92]]
    [[0, 323], [1, 283], [2, 188]]
    [[0, 342], [1, 151], [2, 284]]
