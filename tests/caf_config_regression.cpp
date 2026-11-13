#include <cassert>
#include <cstdint>
#include <limits>
#include <string>

#include "caf/config_value.hpp"
#include "caf/detail/config_consumer.hpp"
#include "caf/init_global_meta_objects.hpp"
#include "caf/node_id.hpp"
#include "caf/pec.hpp"
#include "caf/settings.hpp"

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

int main() {
    caf::core::init_global_meta_objects();
    for (int round = 0; round < 32; ++round) {
        caf::detail::config_list_consumer values;
        values.value(caf::none);
        values.value(true);
        values.value(1.5);
        values.value(caf::timespan{42});
        values.value(caf::uri{});
        values.value(std::string{"synthetic configuration"});
        values.value(caf::config_value::list{});
        values.value(caf::settings{});
        assert(!values.result[0]);
        assert(caf::get<bool>(values.result[1]));
        assert(caf::get<double>(values.result[2]) == 1.5);
        assert(caf::get<caf::timespan>(values.result[3]).count() == 42);
        assert(caf::get<caf::uri>(values.result[4]) == caf::uri{});
        assert(caf::get<std::string>(values.result[5]) == "synthetic configuration");
        assert(caf::get<caf::config_value::list>(values.result[6]).empty());
        assert(caf::get<caf::settings>(values.result[7]).empty());
        for (int64_t index = 0; index < 128; ++index) {
            auto map = values.begin_map();
            map.key("index");
            assert(map.value(index) == caf::pec::success);
            map.key("nested");
            auto nested = map.begin_map();
            nested.key("text");
            assert(nested.value(std::string{"checked"}) == caf::pec::success);
            nested.end_map();
            map.key("items");
            auto items = map.begin_list();
            items.value(index);
            items.value(std::string{"item"});
            assert(items.end_list() == caf::pec::success);
            map.end_map();
        }
        assert(values.result.size() == 136);
        for (int64_t index = 0; index < 128; ++index) {
            const auto& map = caf::get<caf::settings>(values.result[index + 8]);
            assert(map.size() == 3);
            assert(caf::get<int64_t>(map.find("index")->second) == index);
            const auto& nested = caf::get<caf::settings>(map.find("nested")->second);
            assert(caf::get<std::string>(nested.find("text")->second) == "checked");
            const auto& items = caf::get<caf::config_value::list>(map.find("items")->second);
            assert(items.size() == 2);
            assert(caf::get<int64_t>(items[0]) == index);
            assert(caf::get<std::string>(items[1]) == "item");
        }
        caf::settings root;
        caf::detail::config_consumer consumer(root);
        consumer.key("valid");
        assert(consumer.value(uint64_t{7}) == caf::pec::success);
        consumer.key("overflow");
        assert(consumer.value(std::numeric_limits<uint64_t>::max()) == caf::pec::integer_overflow);
        consumer.end_map();
        assert(root.size() == 1);
        assert(caf::get<int64_t>(root.find("valid")->second) == 7);
        auto parsed = caf::make_uri("mediguard://synthetic.invalid/node");
        assert(parsed);
        caf::settings node_config;
        node_config.emplace("node", caf::config_value{*parsed});
        auto node_uri = caf::get_if<caf::uri>(&node_config, "node");
        assert(node_uri);
        auto node = caf::make_node_id(*node_uri);
        assert(node == caf::make_node_id(*parsed));
        assert(caf::get<caf::uri>(node_config.find("node")->second) == *parsed);
    }
}
