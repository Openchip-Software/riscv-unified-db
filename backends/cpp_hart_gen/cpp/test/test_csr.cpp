// Copyright (c) Openchip and Software Technologies, S.L.
// SPDX-License-Identifier: BSD-3-Clause-Clear

// Tests for CSR access through the generated hart.

#include <catch2/catch_test_macros.hpp>
#include <cstdint>
#include <filesystem>
#include <udb/hart_factory.hxx>
#include <udb/iss_soc_model.hpp>

// The rv64 model allows XLEN 32 and 64 in S and U mode, but MXLEN is 64.
// rv64-riscv-tests sets PHYS_ADDR_WIDTH 57 and PMP_GRANULARITY 12.
static udb::HartBase<udb::IssSocModel>* create_rv64_hart(udb::IssSocModel& soc) {
  return udb::HartFactory::create("rv64", 0, std::filesystem::path{UDB_RV64_RISCV_TESTS_CFG}, soc);
}

static void write_csr(udb::HartBase<udb::IssSocModel>* hart, const char* name, uint64_t value) {
  REQUIRE(hart->csr(name)->sw_write(udb::PossiblyUnknownBits<64>{udb::Bits<64>{value}}, udb::Bits<8>{64}));
}

static uint64_t read_csr(udb::HartBase<udb::IssSocModel>* hart, const char* name) {
  return hart->csr(name)->sw_read(udb::Bits<8>{64}).get();
}

TEST_CASE("RV64 pmpaddr keeps address bits above bit 31", "[csr]") {
  udb::IssSocModel soc(1024 * 1024, 0);
  auto* hart = create_rv64_hart(soc);
  hart->reset(0);

  // pmp1cfg.A is OFF after reset, so the bits below PMP_GRANULARITY-2 read as zero
  write_csr(hart, "pmpaddr1", 0x0000010000000400ull);
  REQUIRE(read_csr(hart, "pmpaddr1") == 0x0000010000000400ull);

  // all ones keeps the PHYS_ADDR_WIDTH-2 implemented bits
  write_csr(hart, "pmpaddr1", ~0ull);
  REQUIRE(read_csr(hart, "pmpaddr1") == 0x007ffffffffffc00ull);

  delete hart;
}
