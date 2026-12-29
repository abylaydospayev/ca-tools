# Two three-block affine covering perfect hash families

Construction: Binary-linear maps selected by search on binary planes, developed using the affine CPHF construction of Sherwood, Martirosyan and Colbourn (2006).

Built from: N/A

Program: Deterministic recipe below, including all basis images. No seed or external data is needed.

AI tools used: yes

Abylay Dospayev, Arizona State University. Released under CC BY 4.0.

## Reconstructing the families

Use q = 2^m and number the columns x from 0 through 2^D - 1. Read x as a binary vector with the least significant bit first. Use the polynomial bases modulo X^3 + X + 1 for q = 8 and X^4 + X + 1 for q = 16.

Each row of the basis tables below defines one binary-linear map L. XOR the entries at the set bits of x, starting with zero. Write the result as a + q b in integer notation, with 0 <= a,b < q. Output q^2 + q a + b in that column of the family. This encodes (1,a,b) with the most significant coordinate first.

Develop a block with entries c + s a + t b over the field for all (c,s,t). Keep the q constant rows with s = t = 0 just once across the blocks. For n blocks the row count is n(q^3 - q) + q.

## Search and verification

For the first two maps write the input as (a,b,z) with a,b in GF(q) and z a bit. Use (a,b) and (a^2 + c b + z, b^2 + a + b), with c = 2 for q = 8 and c = 1 for q = 16. This leaves 31 and 127 binary planes respectively. Search for a third map by minimizing the number of remaining planes with zero determinant, mutating one basis image at a time. The basis images below determine the entire result without rerunning the search.

As an independent check, for every nonzero binary u, the binary matrix of the map taking v to the list of determinants det(L(u),L(v)) across the blocks has rank D - 1. Its kernel consists of 0 and u. The differences of any three distinct indices give an independent binary pair, so the corresponding three columns have full field rank in at least one block.

## Basis images

### CPHF_3_128_8_3.txt

    1 2 4 8 16 32 0
    9 20 38 2 52 19 1
    14 20 45 1 51 38 9

### CPHF_3_512_16_3.txt

    1 2 4 8 16 32 64 128 0
    17 36 67 140 1 98 116 72 1
    128 25 38 97 154 242 105 209 30
