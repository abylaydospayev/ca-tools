#include <cstdio>
#include <cstdlib>
int main(int argc,char** argv){
 if(argc!=2)return 2;
 int k=std::atoi(argv[1]);if(k<2)return 2;
 unsigned char input[65536];char output[200000];int col=0;
 while(size_t n=std::fread(input,1,sizeof(input),stdin)){
  size_t z=0;
  for(size_t i=0;i<n;i++){int v=input[i];if(v>99)return 2;
   if(v>=10)output[z++]=char('0'+v/10);
   output[z++]=char('0'+v%10);output[z++]=(++col==k?'\n':' ');
   if(col==k)col=0;
  }
  if(std::fwrite(output,1,z,stdout)!=z)return 2;
 }
 return col||std::ferror(stdin)||std::ferror(stdout);
}
