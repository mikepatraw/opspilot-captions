#include "../policy.hpp"
#include <cassert>
#include <iostream>
int main() {
    using namespace captions;
    assert(same_source({100, 1000}, {100, 1000}, 999));
    assert(!same_source({100, 1000}, {100, 2000}, 999)); // PID reuse
    assert(!same_source({100, 1000}, {200, 1000}, 999));
    assert(!same_source({100, 1000}, {100, 1000}, 100)); // own process
    assert(!same_source({0, 1000}, {0, 1000}, 999));
    assert(!same_source({100, 0}, {100, 0}, 999));
    static_assert(include_tree_mode == 0);
    std::cout << "PASS: 6 identity cases + include-only constant (synthetic, not WASAPI proof)\n";
}
