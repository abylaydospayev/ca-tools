#include <cstdlib>
// Exact repair after a column projection. Keep the tuple counts between deletions.
// The XOR of row IDs in a bucket gives the surviving owner when its count falls to one.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <unordered_map>
#include <vector>
using namespace std;
template<typename Bucket> struct Counts {
    vector<Bucket> count, owners;
    vector<int> private_count;
    vector<int64_t> holes;
    unordered_map<int64_t,int> position;
    Counts(size_t size,int n):count(size),owners(size),private_count(n){}
    void remove(int64_t id,int r){
        if(count[id]==1)--private_count[r];
        owners[id]^=r;
        if(--count[id]==1)++private_count[owners[id]];
        if(count[id]==0){position[id]=holes.size();holes.push_back(id);}
    }
    void add(int64_t id,int r){
        if(count[id]==1)--private_count[owners[id]];
        if(count[id]==0){
            int pos=position.at(id);int64_t last=holes.back();holes[pos]=last;
            position[last]=pos;holes.pop_back();position.erase(id);
        }
        owners[id]^=r;
        if(++count[id]==1)++private_count[r];
    }
};
template<typename Bucket> int repair(int argc,char** av){
    if(argc!=11)return 2;
    int n=stoi(av[2]),k=stoi(av[3]),t=stoi(av[4]),v=stoi(av[5]);
    int seconds=stoi(av[6]),seed=stoi(av[7]),steps=stoi(av[8]),cap=stoi(av[9]);
    if(k<t||t<2||t>10||n<=0||v<2)return 2;
    mt19937 rng(seed);
    vector<uint8_t> a(size_t(n)*k);ifstream in(av[1]);int x;
    for(auto &s:a){if(!(in>>x)||x<0||x>=v)return 2;s=x;}
    if(in>>x)return 2;
    vector<array<int,10>> sets;array<int,10> sel{};
    auto choose=[&](auto&& self,int d,int first)->void{
        if(d==t){sets.push_back(sel);return;}
        for(int c=first;c<=k-t+d;c++){sel[d]=c;self(self,d+1,c+1);}
    };
    choose(choose,0,0);
    int g=sets.size(),vt=1;
    for(int i=0;i<t;i++)vt*=v;
    Counts<Bucket> C(size_t(g)*vt,n);
    vector<vector<pair<int,int>>> inc(k);
    auto code=[&](int r,const array<int,10>& cs){
        const uint8_t *row=a.data()+size_t(r)*k;int q=0;
        for(int j=0;j<t;j++)q=q*v+row[cs[j]];
        return q;
    };
    for(int s=0;s<g;s++){
        for(int r=0;r<n;r++){int64_t id=int64_t(s)*vt+code(r,sets[s]);++C.count[id];C.owners[id]^=r;}
        for(int z=0;z<vt;z++){
            int64_t id=int64_t(s)*vt+z;
            if(!C.count[id])return 3;
            if(C.count[id]==1)++C.private_count[C.owners[id]];
        }
        int weight=1;
        for(int j=t-1;j>=0;j--){inc[sets[s][j]].push_back({s,weight});weight*=v;}
    }
    vector<int> live(n,1),tabu(size_t(n)*k),fail(n);
    int active=n,edits=0,trials=0,accepted=0;
    auto del=[&](int r){for(int s=0;s<g;s++)C.remove(int64_t(s)*vt+code(r,sets[s]),r);live[r]=0;--active;};
    auto restore=[&](int r){for(int s=0;s<g;s++)C.add(int64_t(s)*vt+code(r,sets[s]),r);live[r]=1;++active;};
    auto move=[&](int r,int c,int delta){
        for(auto [s,weight]:inc[c]){
            int64_t id=int64_t(s)*vt+code(r,sets[s]);C.remove(id,r);C.add(id+delta*weight,r);
        }
        a[size_t(r)*k+c]+=delta;
    };
    vector<int> order(n);iota(order.begin(),order.end(),0);
    shuffle(order.begin(),order.end(),rng);
    for(int r:order)if(!C.private_count[r])del(r);
    int pruned=n-active;
    auto now=chrono::steady_clock::now;
    auto until=now()+chrono::seconds(seconds);
    while(active<cap+100&&now()<until&&trials<100 && accepted<std::stoi(std::getenv("CA_REPLAY_ACCEPTED"))){
        int chosen=-1,best=INT32_MAX,ties=0;
        for(int r=0;r<n;r++)if(live[r]){
            int score=C.private_count[r]+4*fail[r];
            if(score<best){best=score;ties=0;}
            if(score==best&&rng()%++ties==0)chosen=r;
        }
        if(chosen<0)break;
        del(chosen);++trials;vector<array<int,3>> history;
        for(int step=0;step<steps&&!C.holes.empty()&&now()<until;step++){
            int64_t id=C.holes[rng()%C.holes.size()];int s=id/vt,z=id%vt;
            array<int,10>d{};for(int j=t-1;j>=0;j--){d[j]=z%v;z/=v;}
            vector<array<int,3>> options;int seen=0;
            for(int r=0;r<n;r++)if(live[r]){
                int jdiff=-1;
                for(int j=0;j<t;j++)if(a[size_t(r)*k+sets[s][j]]!=d[j]){
                    if(jdiff>=0){jdiff=-2;break;}jdiff=j;
                }
                if(jdiff<0)continue;
                int c=sets[s][jdiff];
                array<int,3> opt={r,c,d[jdiff]-a[size_t(r)*k+c]};
                if(++seen<=18)options.push_back(opt);
                else {int at=rng()%seen;if(at<18)options[at]=opt;}
            }
            if(options.empty())break;
            int minloss=INT32_MAX,ntie=0;array<int,3> take{};
            for(auto o:options){
                auto [r,c,delta]=o;int loss=0;
                for(auto [q,w]:inc[c]){
                    int old=q*vt+code(r,sets[q]);
                    loss+=(C.count[old]==1)-(C.count[old+delta*w]==0);
                }
                if(tabu[size_t(r)*k+c]>step&&loss>=0)loss+=3;
                if(loss<minloss){minloss=loss;ntie=0;}
                if(loss==minloss&&rng()%++ntie==0)take=o;
            }
            auto [r,c,delta]=take;move(r,c,delta);history.push_back(take);
            tabu[size_t(r)*k+c]=step+4+rng()%7;
        }
        for(auto [r,c,delta]:history)tabu[size_t(r)*k+c]=0;
        if(C.holes.empty()){++accepted;edits+=history.size();}
        else{
            for(auto i=history.rbegin();i!=history.rend();++i){auto [r,c,delta]=*i;move(r,c,-delta);}
            restore(chosen);++fail[chosen];
            if(!C.holes.empty())throw runtime_error("rollback left a missing interaction");
        }
        if(trials>=12 && active>cap+min(80,trials*2) && accepted*5<trials)break;
    }
    if(active<cap){
        ofstream out(av[10]);for(int r=0;r<n;r++)if(live[r])for(int c=0;c<k;c++)
            out<<int(a[size_t(r)*k+c])<<(c+1==k?'\n':' ');
    }
    cout<<"{\"pruned\":"<<pruned<<",\"trials\":"<<trials<<",\"accepted\":"<<accepted
        <<",\"new_N\":"<<active<<",\"edits\":"<<edits<<"}\n";
    return 0;
}
int main(int argc,char** av){
    if(argc!=11)return 2;
    // Both a tuple multiplicity and the XOR of its row identifiers fit this width.
    if(stoi(av[2])<=UINT16_MAX)return repair<uint16_t>(argc,av);
    return repair<uint32_t>(argc,av);
}
