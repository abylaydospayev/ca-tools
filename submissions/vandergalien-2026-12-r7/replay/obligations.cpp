// Remove a whole partial orbit and explicitly reassign its originally specified
// t-tuples to surviving orbits. Existing specified source coordinates never move.
#include <algorithm>
#include <array>
#include <cstdint>
#include <numeric>
#include <random>
#include <vector>
using namespace std;
extern "C" int obligations(uint8_t* a,int n,int k,int t,int v,int g,int seed,int trials,int maxsave,uint8_t* keep,int* stats){
 if(n<1||k<t||t>6||k>65535)return -1;
 mt19937 rng(seed);vector<array<int,7>> binom(k+1);for(int i=0;i<=k;++i){binom[i][0]=1;for(int j=1;j<=t&&j<=i;++j){long long z=(long long)binom[i-1][j]+binom[i-1][j-1];binom[i][j]=min(z,2000000000LL);}}
 int L=binom[k][t];if(L>3500000)return -2;
 vector<array<uint16_t,6>> sets(L);vector<int> ci(t);iota(ci.begin(),ci.end(),0);
 do{int id=0;for(int j=0;j<t;++j)id+=binom[ci[j]][j+1];for(int j=0;j<t;++j)sets[id][j]=ci[j];int j=t-1;while(j>=0&&ci[j]==k-t+j)--j;if(j<0)break;++ci[j];for(++j;j<t;++j)ci[j]=ci[j-1]+1;}while(true);
 vector<int> order(n),blanks(n);iota(order.begin(),order.end(),0);shuffle(order.begin(),order.end(),rng);
 for(int i=0;i<n;++i)blanks[i]=count(a+size_t(i)*k,a+size_t(i+1)*k,255);
 stable_sort(order.begin(),order.end(),[&](int i,int j){return blanks[i]>blanks[j];});
 vector<uint8_t> protect(n);fill(keep,keep+n,1);int saved=0,attempt=0,edits=0;vector<int> good(k);vector<int> score(size_t(n)*g);
 vector<int> heads(L,-1),degrees(L);vector<int> links,choices,demand;vector<array<int,2>> touched;
 for(int r:order){if(protect[r])continue;if(attempt++>=trials||saved>=maxsave)break;
  auto target=a+size_t(r)*k;demand.clear();
  for(int s=0;s<L;++s){bool need=true;for(int j=0;j<t;++j)if(target[sets[s][j]]==255){need=false;break;}if(need){demand.push_back(s);heads[s]=-1;degrees[s]=0;}}
  links.clear();choices.clear();bool overflow=false;
  for(int d=0;d<n&&!overflow;++d)if(d!=r&&keep[d]){auto row=a+size_t(d)*k;
   for(int h=0;h<g;++h){int m=0;for(int c=0;c<k;++c)if(target[c]!=255&&(row[c]==255||row[c]==target[c]/g*g+(target[c]+h)%g))good[m++]=c;
    if(m<t)continue;int dh=d*g+h;score[dh]=m;
    int ix[6];for(int j=0;j<t;++j)ix[j]=j;
    do{int s=0;for(int j=0;j<t;++j)s+=binom[good[ix[j]]][j+1];
     choices.push_back(dh);links.push_back(heads[s]);heads[s]=links.size()-1;++degrees[s];
     if(links.size()>15000000){overflow=true;break;}
     int j=t-1;while(j>=0&&ix[j]==m-t+j)--j;if(j<0)break;++ix[j];for(++j;j<t;++j)ix[j]=ix[j-1]+1;
    }while(true);
   }}
  if(overflow)break;
  shuffle(demand.begin(),demand.end(),rng);stable_sort(demand.begin(),demand.end(),[&](int s,int h){return degrees[s]<degrees[h];});
  vector<int> locks;touched.clear();bool solved=true;
  for(int s:demand){int best=-1,bestscore=-10000000;
   for(int h=heads[s];h>=0;h=links[h]){int dh=choices[h],d=dh/g,shift=dh%g;auto row=a+size_t(d)*k;int holes=0;bool matches=true;
    for(int j=0;j<t;++j){int c=sets[s][j];if(row[c]==255)++holes;else if(row[c]!=target[c]/g*g+(target[c]+shift)%g){matches=false;break;}}
    if(!matches)continue;int rank=(holes==0?100000:0)-holes*100+4*score[dh]+protect[d]*5;
    if(rank>bestscore){bestscore=rank;best=dh;}if(holes==0&&protect[d])break;
   }
   if(best<0){solved=false;break;}int d=best/g,shift=best%g;auto row=a+size_t(d)*k;
   for(int j=0;j<t;++j){int c=sets[s][j];if(row[c]==255){row[c]=target[c]/g*g+(target[c]+shift)%g;touched.push_back({d,c});}}
   if(!protect[d]){protect[d]=1;locks.push_back(d);}
  }
  if(!solved){for(auto dc:touched)a[size_t(dc[0])*k+dc[1]]=255;for(int d:locks)protect[d]=0;}
  else{keep[r]=0;++saved;edits+=touched.size();}
 }
 stats[0]=attempt;stats[1]=edits;return n-saved;
}
