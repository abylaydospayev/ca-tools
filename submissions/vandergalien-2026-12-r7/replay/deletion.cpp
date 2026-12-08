// Compute three explicit inclusion-minimal row subsets without changing any symbols.
#include <algorithm>
#include <cstdint>
#include <numeric>
#include <random>
#include <vector>
using namespace std;

extern "C" int prune(const uint8_t* rows,int n,int k,int t,int v,uint8_t* best,int* essential) {
    vector<uint8_t> columns(size_t(n)*k), required(n);
    for(int c=0;c<k;++c) for(int i=0;i<n;++i) columns[size_t(c)*n+i]=rows[size_t(i)*k+c];
    int tuples=1;
    for(int j=0;j<t;++j) tuples*=v;
    vector<int> count(tuples),owner(tuples),codes(n),cols(t);
    vector<vector<int>> edges(n);
    vector<int> need;
    size_t links=0;
    for(int phase=0;phase<2;++phase) {
        iota(cols.begin(),cols.end(),0);
        do {
            fill(count.begin(),count.end(),0);
            auto first=columns.data()+size_t(cols[0])*n;
            copy(first,first+n,codes.begin());
            for(int j=1;j<t;++j) {
                auto next=columns.data()+size_t(cols[j])*n;
                for(int i=0;i<n;++i) codes[i]=codes[i]*v+next[i];
            }
            for(int i=0;i<n;++i) {
                int z=codes[i];++count[z];
                if(!phase) owner[z]=i;
                else if(required[i]) count[z]=-n-1;
            }
            for(int z=0;z<tuples;++z) {
                if(!count[z]) return -1;
                if(!phase && count[z]==1) required[owner[z]]=1;
                if(phase && count[z]>0) {owner[z]=int(need.size());need.push_back(count[z]);}
            }
            if(phase) for(int i=0;i<n;++i) if(count[codes[i]]>0) {
                if(++links>120000000) return -2;
                edges[i].push_back(owner[codes[i]]);
            }
            int j=t-1;while(j>=0 && cols[j]==k-t+j)--j;
            if(j<0)break;
            ++cols[j];for(++j;j<t;++j)cols[j]=cols[j-1]+1;
        } while(true);
        *essential=accumulate(required.begin(),required.end(),0);
        if(*essential==n) {fill(best,best+n,1);return n;}
    }
    vector<int> order;for(int i=0;i<n;++i) if(!required[i])order.push_back(i);
    int floor=n+1;
    for(int rep=0;rep<3;++rep) {
        if(rep){mt19937 rng(rep*17863);shuffle(order.begin(),order.end(),rng);}
        if(rep==2)stable_sort(order.begin(),order.end(),[&](int a,int b){return edges[a].size()<edges[b].size();});
        vector<int> counts=need;vector<uint8_t> keep(n,1);int remaining=n;
        for(int i:order) {
            if(any_of(edges[i].begin(),edges[i].end(),[&](int h){return counts[h]<=1;}))continue;
            keep[i]=0;--remaining;
            for(int h:edges[i])--counts[h];
        }
        if(remaining<floor){floor=remaining;copy(keep.begin(),keep.end(),best);}
    }
    return floor;
}
