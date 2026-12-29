# Four strength-three affine covering perfect hash families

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

For 16384 columns over GF(8), I kept the first five maps and searched over changes of binary basis for the final two maps. I selected the sixth map to leave 176 planes, then chose the last map by assigning a basis inside a hyperplane containing many of these planes before assigning the last image. For 32768 columns over GF(8), I kept the first seven maps and used a change of basis to cover the final 102 planes. The lists below reproduce the resulting families exactly without repeating any search.

As an independent check, for every nonzero binary u, the binary matrix of the map taking v to the list of determinants det(L(u),L(v)) across the blocks has rank D - 1. Its kernel consists of 0 and u. The differences of any three distinct indices give an independent binary pair, so the corresponding three columns have full field rank in at least one block.

## Basis images

### CPHF_7_16384_8_3.txt

    1 8 20 2 4 32 0 0 0 0 0 0 0 0
    1 2 4 8 20 35 1 2 4 8 16 32 0 0
    1 2 4 8 16 32 30 47 48 57 62 5 30 1
    1 2 4 8 16 32 2 23 31 48 59 60 39 45
    1 2 4 8 16 32 7 13 9 37 17 29 49 7
    56 45 57 16 52 21 19 60 53 28 29 61 53 5
    15 19 30 5 36 42 31 9 45 12 15 13 32 13

### CPHF_8_32768_8_3.txt

    1 8 20 2 4 32 0 0 0 0 0 0 0 0 0
    1 2 4 8 20 35 1 2 4 8 16 32 0 0 0
    1 2 4 8 16 32 30 47 48 57 62 5 30 1 46
    1 2 4 8 16 32 2 23 31 48 59 60 56 39 33
    1 2 4 8 16 32 3 9 5 33 8 49 46 57 53
    0 0 0 1 2 4 2 8 16 33 23 10 61 42 1
    0 0 0 0 0 1 2 4 1 8 16 36 21 26 1
    61 54 14 59 41 0 17 23 25 34 3 37 59 4 9

### CPHF_9_65536_8_3.txt

    1 8 20 2 4 32 0 0 0 0 0 0 0 0 0 0
    1 2 4 8 20 35 1 2 4 8 16 32 0 0 0 0
    1 2 4 8 16 32 30 47 48 57 62 5 30 1 46 2
    1 2 4 8 16 32 2 23 31 48 59 60 39 61 12 41
    1 2 4 8 16 32 4 9 2 60 63 22 8 23 53 2
    1 2 4 4 8 1 16 32 26 28 15 20 53 43 3 7
    0 0 0 1 0 0 2 4 8 16 25 32 4 60 18 63
    0 0 0 0 0 0 1 1 2 4 8 7 6 17 41 28
    0 0 0 0 0 0 1 0 0 0 1 0 0 2 8 56

### CPHF_6_32768_16_3.txt

    1 16 36 70 2 4 8 128 0 0 0 0 0 0 0
    1 2 4 8 16 36 87 217 5 1 2 8 16 32 64
    1 2 4 8 16 32 64 128 88 236 118 23 182 119 156
    1 2 4 8 16 32 64 128 2 20 54 39 15 141 161
    0 0 0 0 1 0 2 4 8 16 32 65 213 35 136
    0 0 0 0 0 0 1 0 2 1 2 4 16 34 94
