# Five strength-three affine covering perfect hash families

Construction: Binary-linear maps selected by conditional expectations, developed using the affine CPHF construction of Sherwood, Martirosyan and Colbourn (2006).

Built from: N/A

Program: Deterministic recipe below, including all basis images. No seed or external data is needed.

AI tools used: yes

Abylay Dospayev, Arizona State University. Released under CC BY 4.0.

## Reconstructing the families

Use q = 2^m and number the columns x from 0 through 2^D - 1. Read x as a binary vector with the least significant bit first. Use the polynomial bases modulo X^3 + X + 1 for q = 8 and X^4 + X + 1 for q = 16.

Each row of the basis tables below defines one binary-linear map L. XOR the entries at the set bits of x, starting with zero. Write the result as a + q b in integer notation, with 0 <= a,b < q. Output q^2 + q a + b in that column of the family. This encodes (1,a,b) with the most significant coordinate first.

Develop a block with entries c + s a + t b over the field for all (c,s,t). Keep the q constant rows with s = t = 0 just once across the blocks. For n blocks the row count is n(q^3 - q) + q.

## Search and verification

Start with all two-dimensional binary subspaces of the column index space. Choose each map one basis image at a time, in increasing bit order. Minimize the conditional expected number of subspaces still uncovered at the end of that block, breaking ties by the smallest integer image a + q b. Future basis images are independent uniform pairs for the expectation.

For each remaining plane, intersect it with the span of the assigned basis vectors. If this intersection has dimension zero, the failure probability is (q^2 + q - 1)/q^3. For dimension one use 1 if the known nonzero vector maps to zero, and 1/q otherwise. For dimension two use 1 for a zero field determinant and 0 otherwise. Keep only the failed planes after each block and stop when none remain.

As an independent check, for every nonzero binary u, the binary matrix of the map taking v to the list of determinants det(L(u),L(v)) across the blocks has rank D - 1. Its kernel consists of 0 and u. The differences of any three distinct indices give an independent binary pair, so the corresponding three columns have full field rank in at least one block.

## Basis images

### CPHF_4_512_8_3.txt

    1 8 20 2 4 32 0 0 0
    1 2 4 8 20 35 1 2 4
    1 2 4 8 16 32 30 47 17
    0 0 0 1 2 4 4 8 26

### CPHF_5_1024_8_3.txt

    1 8 20 2 4 32 0 0 0 0
    1 2 4 8 20 35 1 2 4 8
    1 2 4 8 16 32 30 47 24 1
    1 2 4 2 3 8 16 34 59 5
    0 0 0 1 1 1 1 2 8 26

### CPHF_6_4096_8_3.txt

    1 8 20 2 4 32 0 0 0 0 0 0
    1 2 4 8 20 35 1 2 4 8 16 32
    1 2 4 8 16 32 30 47 48 57 62 5
    1 2 4 8 16 32 2 26 21 58 39 20
    1 0 0 2 4 3 8 17 31 46 22 12
    0 0 0 0 0 1 2 0 4 8 16 55

### CPHF_7_8192_8_3.txt

    1 8 20 2 4 32 0 0 0 0 0 0 0
    1 2 4 8 20 35 1 2 4 8 16 32 0
    1 2 4 8 16 32 30 47 48 57 62 5 30
    1 2 4 8 16 32 2 23 31 18 50 51 47
    1 0 2 4 3 8 16 10 32 28 23 29 14
    0 0 0 0 1 2 4 2 8 15 18 45 9
    0 0 0 0 0 0 0 0 0 1 2 8 30

### CPHF_5_8192_16_3.txt

    1 16 36 70 2 4 8 128 0 0 0 0 0
    1 2 4 8 16 36 87 217 5 1 2 8 16
    1 2 4 8 16 32 64 128 88 236 118 23 36
    1 2 1 0 4 8 16 24 32 68 217 173 7
    0 0 0 0 0 1 0 1 2 4 16 32 82
