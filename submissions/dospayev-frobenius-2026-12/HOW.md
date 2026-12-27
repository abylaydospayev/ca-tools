# CA(162744, 5, 65, 8) from Frobenius overlaps

Construction: Generalized Bush CPHF with five evaluation points on a Frobenius path. Apply a field automorphism separately to each block and keep the first occurrence of each row before an additional deletion step.

Built from: The formula of K. Shokri, L. Moura and B. Stevens, [Covering Perfect Hash Families from a Generalization of Bush's Orthogonal Array Construction](https://arxiv.org/abs/2612.15106), with the evaluation points and overlap rule below. No array file was used as input.

Program: Deterministic Python and NumPy generation from the complete recipe below. All indices are zero-based.

AI tools used: yes

## Reproduction

Use GF(8) with modulus Y^3+Y+1, in binary codes with the constant coefficient least significant. In its quadratic extension take theta^2=theta+1. For a field code b put L_b(v+w theta)=v+b w.

Take the five pairs (b,s) in this order: (2,0), (5,2), (6,1), (3,0), (4,2). For each pair form a 5 by 65 matrix. In column j from 0 to 63 take r=(j mod 8)+floor(j/8) theta using the two integers as field codes. In row i from 0 to 4 put L_b(r^i) raised to 2^s, taking r^0=1. Append the last unit vector as column 64.

In each block take every linear combination of its five matrix rows over GF(8), using the coefficient tuples in lexicographic order on codes 0 through 7 with the last coefficient varying fastest. Process blocks in the order above. Keep each length-65 row only on its first occurrence. Write the symbols as space-separated integer codes, one row per line.

## Coverage and size before further deletions

Before applying the automorphisms, any five columns give a determinant polynomial in b of degree at most four. Modulo Y^2+Y+1 in the evaluation variable, this is a nonzero Vandermonde determinant over the extension, expanding along the last unit vector when present. At least one of the five distinct evaluations therefore has full rank. Field automorphisms preserve rank and deleting duplicates preserves coverage.

The first generator row is shared by all five blocks. Consecutive points satisfy b_next=b^2+1 and s_next=s-1 modulo 3. Thus L_next(z^2)=L_b(z)^2 and row 1 of each transformed matrix equals row 2 of the next, including at column 64. Each neighboring pair therefore shares 64 rows, eight of which belong to the common line. This saves 4 times 8 plus 4 times 56 rows from 5 times 32768. Direct deduplication gives exactly 163584 rows.

Local verification checked all 8259888 five-column sets for a full-rank block and compared the submitted array row by row with the reconstructed expansion.

## Further deletions and coverage


Start with the 163584 rows above, preserving order. Blocks are numbered 0 through 4. Delete each indicated output row from the list of distinct rows. For a block i=1,2,3,4 and a value b in GF(8), consider the group of inputs

    (a, 0, b c, 0, c),   a arbitrary, c nonzero.

The group has 56 rows. Its finite projections survive at the preceding block with input (a,b c,c,0,0). If this input was deduplicated, an identical complete row remains and has final entry zero. No such row is removed in this step. Remove the following b values, in field codes (modulus Y^3+Y+1, low bit constant).

| Block | Deleted b |
|---|---|
| 1 | 0, 1, 4 |
| 2 | 0, 1, 5 |
| 3 | 1, 2, 6, 7 |
| 4 | 0, 2, 4, 5, 6 |

There are 15 groups. Direct set comparison verifies that 840 distinct rows disappear and that the set of projections on the first 64 columns is unchanged. All rows ending in zero survive. The preceding one-head theorem does not justify these simultaneous deletions. The following exhaustive argument does.

Select four finite columns in increasing order. For nonzero last entry c, divide all outputs by c, then subtract the first finite output from the four finite outputs. This is valid because the constant generator row has last entry zero. Scaling the inputs by a nonzero field element and adding to the constant coefficient preserve every deletion group. Every target therefore has a representative (0,u,v,w,1). There are 512 representatives. Conversely, a match for each representative gives all unnormalized targets.

Our verifier enumerates each of the 635376 four-sets, each block and the 512 coefficient tuples (0,x,y,z,1). Subtracting the first output is XOR in the chosen field encoding. For a target covered by an input outside the 32 candidate groups there is no constraint. Otherwise its mask lists the candidate groups that cover it. There are 56 distinct masks. Bit 8(i-1)+b denotes group (i,b). Keeping the groups of mask 0x8a39dcec meets every constraint. This proves coverage for all sets involving the extra column. The other 7624512 sets inherit the verified finite coverage, giving 8259888 sets in total.


The final size is 163584 minus 15 times 56, giving 162744 rows.
