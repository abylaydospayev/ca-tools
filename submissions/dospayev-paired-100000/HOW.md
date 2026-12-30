Construction: Binary-linear Sherwood CPHFs with a shared coordinate in disjoint pairs of blocks. We use the affine development of Sherwood, Martirosyan and Colbourn (2006) and paired restrictions as in Wagner, Colbourn and Simos (2022).

Built from: N/A

Program: Rank-one perturbations for the two smaller families and conditional expectation with hyperplane completion for the larger ones. Recreate the certificates deterministically using the basis images below.

AI tools used: yes

Abylay Dospayev, Arizona State University.

## GF(8), 512 and 4096 columns

For each column index from 0 through k-1 XOR the entries selected by the set bits in its binary expansion, least significant bit first. Each line describes one block. Unpack each result as a+8b and write 64+8a+b, using the polynomial basis modulo X^3+X+1. Include the constant rows once. The first two blocks agree on a, allowing the additional 56 shared nonconstant rows to be included only once.

For every nonzero binary vector u the binary rank of the stacked linear map v -> (det(L_i u,L_i v))_i is D-1. Thus the kernel is exactly {0,u}. Subtracting the first point from a triple gives independent binary differences, so a nonsingular block realizes all words.

### k = 512

    9 42 48 8 15 63 30 24 63
    33 10 40 8 47 23 54 16 39
    57 34 49 30 42 51 1 26 25
    13 40 50 53 36 12 19 9 52

### k = 4096

    13 12 31 52 8 19 30 6 33 29 60 22
    29 60 23 44 32 51 54 38 41 5 60 22
    21 3 11 59 14 22 2 52 57 60 40 50
    37 35 44 30 57 24 61 48 38 3 28 37
    52 26 30 53 55 48 43 41 6 40 37 17
    57 62 17 35 27 52 30 43 2 37 37 63

## 100000 columns

For each block use one line below. For column x = 0,...,99999 XOR together the entries selected by the set bits of x, least significant bit first. Unpack the result as a + q b (integer packing), and write q^2 + q a + b to the certificate. Field elements are bit masks in the polynomial basis modulo X^3+X+1 or X^4+X+1 respectively.

Develop each block into rows c+s a+t b over the field. Include the constant rows once overall. In the first three consecutive disjoint pairs for q=8 and the first pair for q=16, a agrees throughout the pair. Omit t=0, s nonzero in the second block of each pair. Thus N=n(q^3-q)+q-p(q^2-q) for p pairs.

The search greedily covered binary planes by conditional expectations, imposing equal first coordinates within pairs and using a hyperplane for the last block. For every nonzero binary u in dimension 17 the stacked map v -> (det(L_i u,L_i v))_i has binary rank 16. Its kernel is exactly {0,u}. Hence any distinct triple, translated by its first point, gives two differences independent over the field in some block, so the affine rows cover all assignments. Restricting the columns preserves coverage.

### q = 8

    1 8 20 2 4 32 0 0 0 0 0 0 0 0 0 0 0
    1 8 4 18 28 32 8 16 32 0 0 0 0 0 0 0 0
    1 2 4 8 16 32 4 62 3 54 1 28 2 4 8 0 0
    1 2 4 8 16 32 12 6 27 38 41 60 10 4 8 40 8
    1 2 4 8 16 32 1 4 10 28 4 14 57 52 26 61 63
    1 2 4 8 16 32 9 28 58 36 4 14 9 12 42 61 23
    0 1 0 1 2 4 8 16 32 11 57 45 25 36 62 41 13
    0 0 0 1 2 4 3 0 8 16 32 13 35 9 32 31 9
    0 0 0 0 0 1 0 0 2 3 4 8 16 33 7 56 31
    34 12 59 37 4 31 43 41 58 49 30 33 41 60 49 18 29

### q = 16

    1 16 36 70 2 4 8 128 0 0 0 0 0 0 0 0 0
    1 16 4 6 34 116 8 240 176 16 32 64 0 0 0 0 0
    1 2 4 8 16 32 64 168 111 152 147 177 41 18 2 13 132
    1 2 4 8 16 32 64 128 1 46 132 212 165 56 91 68 87
    0 1 2 2 4 8 16 32 57 64 128 49 24 68 209 73 8
    0 0 0 0 1 2 4 3 8 16 4 32 64 136 212 204 102
    218 16 215 38 198 173 165 145 237 195 107 70 214 100 253 92 131
