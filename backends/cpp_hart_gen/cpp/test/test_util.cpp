
#include <catch2/catch_test_macros.hpp>
#include <udb/defines.hpp>
#include <udb/hart_factory.hxx>
#include <udb/iss_soc_model.hpp>
#include <udb/util.hpp>

using namespace udb;

TEST_CASE("concat", "[util]") {
  Bits<4> a{0x1};
  Bits<4> b{0x2};
  Bits<4> c{0x3};
  REQUIRE(concat(a, b, c) == 0x123_b);
}

// Regression test for highest_set_bit(0), the return code from which,
// when cast with `$signed`, needs to be -1.
static const std::string cfg_yaml = R"(
$schema: https://riscv.org/udb/schemas/config_schema-0.1.0.json
kind: architecture configuration
type: fully configured
name: rv64-highest-set-bit-test
description: For highest_set_bit() testing

implemented_extensions:
  - [I, "2.1"]

params:
  MXLEN: 64
)";

TEST_CASE("highest_set_bit(0) returns -1", "[util]") {
  IssSocModel soc(1024 * 1024, 0);
  auto* hart_base = HartFactory::create("rv64", 0, cfg_yaml, soc);
  auto* hart = static_cast<Rv64_Hart<IssSocModel>*>(hart_base);

  REQUIRE(hart->highest_set_bit(Bits<64>{0}).make_signed() == SignedBits<8>{-1});

  delete hart_base;
}

TEST_CASE("highest_set_bit finds the top set bit", "[util]") {
  IssSocModel soc(1024 * 1024, 0);
  auto* hart_base = HartFactory::create("rv64", 0, cfg_yaml, soc);
  auto* hart = static_cast<Rv64_Hart<IssSocModel>*>(hart_base);

  REQUIRE(hart->highest_set_bit(Bits<64>{0x1}) == Bits<8>{0});
  REQUIRE(hart->highest_set_bit(Bits<64>{0x8000000000000000ULL}) == Bits<8>{63});

  delete hart_base;
}

// A configuration in the form that the configuration schema defines: a relative
// $schema reference and implemented extensions as { name, version } objects,
// with the '=' that the schema allows before the version.
static const std::string schema_form_cfg_yaml = R"(
$schema: config_schema.json#
kind: architecture configuration
type: fully configured
name: rv64-schema-form-test
description: Configuration in the form of config_schema.json

implemented_extensions:
  - { name: I, version: "= 2.1" }

params:
  MXLEN: 64
)";

TEST_CASE("HartFactory accepts a configuration in schema form", "[util]") {
  IssSocModel soc(1024 * 1024, 0);
  HartBase<IssSocModel>* hart_base = nullptr;
  REQUIRE_NOTHROW(hart_base = HartFactory::create("rv64", 0, schema_form_cfg_yaml, soc));
  REQUIRE(hart_base != nullptr);
  delete hart_base;
}
