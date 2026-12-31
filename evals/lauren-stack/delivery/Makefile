.PHONY: check measure
check:
	$(CXX) -std=c++11 -O2 -Isrc set.cpp src/butil/containers/case_ignored_flat_map.cpp -l:libglog.so.0 -o .build-set
	./.build-set
measure:
	$(CXX) -std=c++17 -O2 -Isrc clock.cpp src/butil/time.cpp -o .build-clock
	$(CXX) -std=c++17 -O2 -Isrc -DBUTIL_USE_CPU_FREQUENCY=1 clock.cpp src/butil/time.cpp -o .build-freq
	./.build-clock
	./.build-freq
