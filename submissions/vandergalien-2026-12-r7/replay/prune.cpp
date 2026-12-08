// Fast exact reverse-greedy redundant-row pruner for CA(N; t, k, v).
// Verifies 0 missing interactions, then scans initially non-essential rows in
// reverse index order (n-1 .. 0), deleting any row whose removal keeps every
// (t-subset, t-tuple) coverage count >= 1.
// Guaranteed output: 0 missing interactions AND 100% row essentiality.
// Usage: prune_essential <file> <N> <t> <k> <v>
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace std;

int main(int argc, char** argv) {
    if (argc != 6) {
        cerr << "Usage: prune_essential <file> <N> <t> <k> <v>\n";
        return 2;
    }
    string path = argv[1];
    int n = stoi(argv[2]);
    int t = stoi(argv[3]);
    int k = stoi(argv[4]);
    int v = stoi(argv[5]);
    if (n < 1 || t < 1 || t > 10 || k < t || v < 2) return 2;

    vector<vector<uint8_t>> mat(n, vector<uint8_t>(k));
    ifstream input(path);
    if (!input) return 2;
    string line;
    int rows_read = 0;
    while (getline(input, line)) {
        if (line.empty() || rows_read >= n) return 2;
        istringstream iss(line);
        for (int c = 0; c < k; ++c) {
            int val;
            if (!(iss >> val) || val < 0 || val >= v) return 2;
            mat[rows_read][c] = static_cast<uint8_t>(val);
        }
        string extra;
        if (iss >> extra) return 2;
        ++rows_read;
    }
    if (rows_read != n) return 2;

    size_t vt = 1;
    for (int i = 0; i < t; ++i) vt *= static_cast<size_t>(v);

    vector<array<int, 10>> subsets;
    array<int, 10> cur{};
    auto gen = [&](auto&& self, int start, int depth) -> void {
        if (depth == t) {
            subsets.push_back(cur);
            return;
        }
        for (int c = start; c <= k - (t - depth); ++c) {
            cur[depth] = c;
            self(self, c + 1, depth + 1);
        }
    };
    gen(gen, 0, 0);

    size_t nsub = subsets.size();
    vector<uint32_t> counts(nsub * vt, 0);
    vector<int32_t> owner(vt);
    vector<uint8_t> init_ess(n, 0);
    uint64_t missing = 0;

    for (size_t s = 0; s < nsub; ++s) {
        const auto& cs = subsets[s];
        uint32_t* cnt = counts.data() + s * vt;
        for (int r = 0; r < n; ++r) {
            const auto& row = mat[r];
            size_t p = 0;
            for (int j = 0; j < t; ++j) p = p * v + row[cs[j]];
            if (cnt[p]++ == 0) owner[p] = r;
        }
        for (size_t p = 0; p < vt; ++p) {
            if (cnt[p] == 0) ++missing;
            else if (cnt[p] == 1) init_ess[owner[p]] = 1;
        }
    }

    if (missing != 0) {
        cerr << "Input array has " << missing << " missing interactions!\n";
        return 1;
    }

    vector<int> deleted;
    for (int r = n - 1; r >= 0; --r) {
        if (init_ess[r]) continue;
        const auto& row = mat[r];
        bool can_del = true;
        for (size_t s = 0; s < nsub; ++s) {
            const auto& cs = subsets[s];
            size_t p = 0;
            for (int j = 0; j < t; ++j) p = p * v + row[cs[j]];
            if (counts[s * vt + p] <= 1) {
                can_del = false;
                break;
            }
        }
        if (can_del) {
            deleted.push_back(r);
            for (size_t s = 0; s < nsub; ++s) {
                const auto& cs = subsets[s];
                size_t p = 0;
                for (int j = 0; j < t; ++j) p = p * v + row[cs[j]];
                --counts[s * vt + p];
            }
        }
    }

    sort(deleted.begin(), deleted.end());
    cout << "{\"orig_n\":" << n
         << ",\"final_n\":" << (n - static_cast<int>(deleted.size()))
         << ",\"deleted_count\":" << deleted.size()
         << ",\"deleted_indices\":[";
    for (size_t i = 0; i < deleted.size(); ++i) {
        if (i) cout << ",";
        cout << deleted[i];
    }
    cout << "]}\n";
    return 0;
}
