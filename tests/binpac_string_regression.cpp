#include <cassert>
#include <cstring>
#include <string>

#include "pac_cstr.h"
#include "pac_exception.h"

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

bool FLAGS_pac_debug = false;
std::string input_filename = "synthetic-literal";
int line_number = 1;

void check_literal(const std::string& source, const std::string& expected) {
    ConstString value{source};
    assert(value.str() == source);
    assert(value.unescaped() == expected);
}

void check_valid_literals() {
    check_literal("\"\"", "");
    check_literal("\"plain text\"", "plain text");
    check_literal("\"\\b\\f\\n\\r\\t\\a\\v\"", "\b\f\n\r\t\a\v");
    check_literal("\"a\\\"b\"", "a\"b");
    check_literal("\"a\\\\b\"", "a\\b");
    check_literal("\"\\1\\12\\123\"", std::string{"\1\12S", 3});
    check_literal("\"\\x41\\x42z\"", "ABz");
    check_literal("\"\\x0ddir\"", "\rdir");
    check_literal("\"\\0100\"", std::string{"\b0", 2});
    check_literal("\"\\q\"", "q");
    check_literal("\"\\777\"", std::string(1, static_cast<char>(255)));
    check_literal("\"a\\0b\"", "a");
    check_literal("\"\\x00tail\"", "");
    check_literal("\"" + std::string(65536, 'a') + "\"", std::string(65536, 'a'));
}

void check_invalid_literals() {
    for (const auto& source : {
             std::string{}, std::string{"\""}, std::string{"plain\""},
             std::string{"\"plain"}, std::string{"\"a\"b\""}, std::string{"\"a\\\""},
             std::string{"\"\\xg\""}, std::string{"\"\\x\""}, std::string{"\"a\0b\"", 5}}) {
        bool rejected = false;
        try {
            ConstString value{source};
        } catch (const Exception& error) {
            rejected = true;
            assert(std::strstr(error.what(), "synthetic-literal:1") != nullptr);
        }
        assert(rejected);
    }
}

int main() {
    for (int round = 0; round < 32; ++round) {
        check_valid_literals();
        check_invalid_literals();
    }
}
