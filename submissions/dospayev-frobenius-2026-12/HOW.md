# CA(161736, 5, 65, 8) by shifted last symbols

Construction: Generalized Bush CPHF with Frobenius overlaps, independent translations in the last column, and removal of inputs whose finite projections survive.

Built from: The generalized Bush construction of K. Shokri, L. Moura and B. Stevens, [arXiv:2612.15106](https://arxiv.org/abs/2612.15106). Generated directly from the formula with the choices below.

Program: Deterministic Python and NumPy implementation of this complete recipe, with zero-based indices.

AI tools used: yes

## Recipe

Use GF(8) with modulus Y^3+Y+1. Codes are binary with constant coefficient least significant, so addition is XOR. In its quadratic extension take theta^2=theta+1. Define L_b(v+w theta)=v+b w.

Use (b,s)=(2,0),(5,2),(6,1),(3,0),(4,2) in this order, with block numbers i=0,...,4. For each pair make a 5 by 65 matrix T_i. In column j from 0 to 63 take r=(j mod 8)+floor(j/8) theta using field codes. In row u from 0 to 4 put L_b(r^u) raised to 2^s, with r^0=1. Append the last unit vector as column 64.

Enumerate inputs x=(x0,x1,x2,x3,x4) in lexicographic order on codes 0 through 7 with x4 varying fastest. Omit the following inputs before output.

* Blocks 0 through 3: omit exactly those with x3=x4=0.
* Block 4: omit exactly those with x1 nonzero and x2=x3=x4=0.

For each retained input form x T_i over GF(8), then XOR the last symbol with the block number i. Concatenate blocks in order. There are 5 times 32768 minus 4 times 512 minus 56 = 161736 rows.

## Coverage

Before the automorphisms, a determinant of five columns has degree at most four in the evaluation variable. It is nonzero since reduction modulo the quadratic defining the extension gives a Vandermonde determinant (expand along the last unit column if present). Thus at least one of the five evaluations gives full rank. The automorphisms preserve rank.

On the finite columns, rows 0,1,2 of T_i coincide with rows 0,2,4 of T_(i+1) for i<4. This follows from b_next=b^2+1 and s_next=s-1 modulo 3. The four forward transfers (a,b,c,0,0) to (a,0,b,0,c) preserve the finite output. To see the wrap from block 4, the next two field codes after 4 are 7 and 2, hence finite row 1 of T_4 equals finite row 4 of T_0. Thus each omitted input (a,b,0,0,0) of block 4 transfers to (a,0,0,0,b) of block 0, which is retained. Following forward transfers reaches a retained input or this wrap, so every finite output survives.

For four finite columns and the last column the determinant has degree at most three after expansion along the last unit column. At least two blocks have full rank. For any requested last symbol only one block at most loses any inputs giving that symbol, since every omitted input had x4=0 and its shifted last symbol would be the block number. Another full-rank block still covers the word.

Local checks compared all entries to the recipe, checked equality of the finite projection sets, and counted full-rank blocks for every one of the 635376 four-sets of finite columns. The original matrices were checked on all 8259888 five-sets.
