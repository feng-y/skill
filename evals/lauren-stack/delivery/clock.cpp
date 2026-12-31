#include <butil/time.h>
#include <cstdio>
#include <unistd.h>
int main() {
    const auto start = butil::gettimeofday_us();
    butil::Timer timer(butil::Timer::STARTED);
    sleep(5);
    timer.stop();
    printf("Timer=%.3fms gettimeofday=%.3fms\n", timer.m_elapsed(0.0), (butil::gettimeofday_us() - start)/1000.0);
}
