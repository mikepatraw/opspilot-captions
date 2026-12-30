#pragma once
#include <cstdint>

namespace captions {
struct Identity { std::uint32_t pid; std::uint64_t created; };
inline bool same_source(Identity selected, Identity observed, std::uint32_t self) {
    return selected.pid != 0 && selected.pid != self && selected.created != 0 &&
        selected.pid == observed.pid && selected.created == observed.created;
}
// Application-loopback mode 0 is INCLUDE_TARGET_PROCESS_TREE. Never EXCLUDE.
inline constexpr std::uint32_t include_tree_mode = 0;
}
