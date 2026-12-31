#include "butil/containers/case_ignored_flat_map.h"
int main(){
  butil::CaseIgnoredFlatSet s;
  if(s.init(32)!=0)return 1;
  s.insert("Hello");
  s.insert("hello");
  return s.size()!=1 || !s.seek("HELLO") || s.seek("other");
}
