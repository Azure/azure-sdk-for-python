//! Reads which CPU a compiled library file was built for, and checks it against
//! the CPU of the current build.
//!
//! Supports Windows (PE), Linux (ELF) and macOS (Mach-O) files. A macOS universal
//! file can hold copies for several CPUs; copies for unknown CPUs are skipped. On
//! Linux, the file must also match the build's pointer width (32 or 64 bits).
//!
//! `build.rs` uses this file. The crate's tests also compile it, so the header
//! readers can be tested.
//!
//! The file is never loaded, so this does not check its dependencies or whether
//! it works.

use std::fs;
use std::path::Path;

/// The CPUs this file can recognize.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum BinaryArchitecture {
    X86,
    X86_64,
    Arm,
    Aarch64,
}

/// Returns an error when the file at `path` was not built for the Cargo target
/// CPU (and, on Linux, pointer width).
pub fn validate_binary_architecture(
    path: &Path,
    target_os: &str,
    target_arch: &str,
    target_pointer_width: &str,
) -> Result<(), String> {
    let expected = target_architecture(target_arch)
        .ok_or_else(|| format!("unsupported QueryPlanInterop target architecture {target_arch}"))?;
    let bytes =
        fs::read(path).map_err(|error| format!("failed to read {}: {error}", path.display()))?;
    let architectures = if target_os == "linux" {
        let (architecture, binary_pointer_width) = detect_elf_architecture(&bytes)?;
        let expected_pointer_width = target_pointer_width.parse::<u8>().map_err(|error| {
            format!("invalid Cargo target pointer width {target_pointer_width}: {error}")
        })?;
        if binary_pointer_width != expected_pointer_width {
            return Err(format!(
                "{} is an ELFCLASS{binary_pointer_width} binary, not the Cargo target's \
                 {expected_pointer_width}-bit class",
                path.display()
            ));
        }
        vec![architecture]
    } else {
        detect_architectures(&bytes, target_os)?
    };
    if architectures.contains(&expected) {
        Ok(())
    } else {
        Err(format!(
            "{} contains architectures {architectures:?}, not the Cargo target {target_arch}",
            path.display()
        ))
    }
}

/// Maps Cargo's target CPU name to a `BinaryArchitecture`.
fn target_architecture(target_arch: &str) -> Option<BinaryArchitecture> {
    match target_arch {
        "x86" => Some(BinaryArchitecture::X86),
        "x86_64" => Some(BinaryArchitecture::X86_64),
        "arm" => Some(BinaryArchitecture::Arm),
        "aarch64" => Some(BinaryArchitecture::Aarch64),
        _ => None,
    }
}

/// Reads the CPUs recorded in a library file for `target_os`.
fn detect_architectures(bytes: &[u8], target_os: &str) -> Result<Vec<BinaryArchitecture>, String> {
    match target_os {
        "windows" => detect_pe_architecture(bytes).map(|architecture| vec![architecture]),
        "linux" => detect_elf_architecture(bytes).map(|(architecture, _)| vec![architecture]),
        "macos" => detect_mach_o_architectures(bytes),
        unsupported => Err(format!(
            "QueryPlanInterop binary inspection is not supported on {unsupported}"
        )),
    }
}

/// Reads the CPU from a Windows PE file.
fn detect_pe_architecture(bytes: &[u8]) -> Result<BinaryArchitecture, String> {
    if bytes.get(..2) != Some(b"MZ") || bytes.len() < 0x40 {
        return Err("QueryPlanInterop DLL does not have a valid DOS header".to_string());
    }
    let pe_offset = read_u32(bytes, 0x3c, Endianness::Little)? as usize;
    if bytes.get(pe_offset..pe_offset + 4) != Some(b"PE\0\0") {
        return Err("QueryPlanInterop DLL does not have a valid PE header".to_string());
    }
    let machine = read_u16(bytes, pe_offset + 4, Endianness::Little)?;
    match machine {
        0x014c => Ok(BinaryArchitecture::X86),
        0x8664 => Ok(BinaryArchitecture::X86_64),
        0x01c0 | 0x01c4 => Ok(BinaryArchitecture::Arm),
        0xaa64 => Ok(BinaryArchitecture::Aarch64),
        _ => Err(format!(
            "QueryPlanInterop DLL has unsupported PE machine 0x{machine:04x}"
        )),
    }
}

/// Reads the CPU and pointer width (32 or 64) from a Linux ELF file.
fn detect_elf_architecture(bytes: &[u8]) -> Result<(BinaryArchitecture, u8), String> {
    if bytes.get(..4) != Some(b"\x7fELF") || bytes.len() < 20 {
        return Err("QueryPlanInterop library does not have a valid ELF header".to_string());
    }
    let pointer_width = match bytes[4] {
        1 => 32,
        2 => 64,
        value => return Err(format!("ELF header has unsupported class {value}")),
    };
    let endianness = match bytes[5] {
        1 => Endianness::Little,
        2 => Endianness::Big,
        value => return Err(format!("ELF header has unsupported data encoding {value}")),
    };
    let machine = read_u16(bytes, 18, endianness)?;
    match machine {
        3 => Ok((BinaryArchitecture::X86, pointer_width)),
        62 => Ok((BinaryArchitecture::X86_64, pointer_width)),
        40 => Ok((BinaryArchitecture::Arm, pointer_width)),
        183 => Ok((BinaryArchitecture::Aarch64, pointer_width)),
        _ => Err(format!(
            "QueryPlanInterop library has unsupported ELF machine {machine}"
        )),
    }
}

/// Reads the CPUs from a macOS Mach-O file, either a single-CPU file or a
/// universal file.
fn detect_mach_o_architectures(bytes: &[u8]) -> Result<Vec<BinaryArchitecture>, String> {
    let magic = bytes
        .get(..4)
        .ok_or_else(|| "QueryPlanInterop library has a truncated Mach-O header".to_string())?;
    match magic {
        [0xfe, 0xed, 0xfa, 0xce] | [0xfe, 0xed, 0xfa, 0xcf] => {
            thin_mach_o_architecture(bytes, Endianness::Big).map(|architecture| vec![architecture])
        }
        [0xce, 0xfa, 0xed, 0xfe] | [0xcf, 0xfa, 0xed, 0xfe] => {
            thin_mach_o_architecture(bytes, Endianness::Little)
                .map(|architecture| vec![architecture])
        }
        [0xca, 0xfe, 0xba, 0xbe] => {
            detect_universal_mach_o_architectures(bytes, Endianness::Big, 20)
        }
        [0xbe, 0xba, 0xfe, 0xca] => {
            detect_universal_mach_o_architectures(bytes, Endianness::Little, 20)
        }
        [0xca, 0xfe, 0xba, 0xbf] => {
            detect_universal_mach_o_architectures(bytes, Endianness::Big, 32)
        }
        [0xbf, 0xba, 0xfe, 0xca] => {
            detect_universal_mach_o_architectures(bytes, Endianness::Little, 32)
        }
        _ => Err("QueryPlanInterop library does not have a valid Mach-O header".to_string()),
    }
}

/// Reads the CPU from a single-CPU Mach-O file.
fn thin_mach_o_architecture(
    bytes: &[u8],
    endianness: Endianness,
) -> Result<BinaryArchitecture, String> {
    let cpu_type = read_u32(bytes, 4, endianness)?;
    mach_o_architecture(cpu_type)
}

/// Reads the CPUs from a universal Mach-O file. Each record is `entry_size`
/// bytes: 20, or 32 in the 64-bit form.
fn detect_universal_mach_o_architectures(
    bytes: &[u8],
    endianness: Endianness,
    entry_size: usize,
) -> Result<Vec<BinaryArchitecture>, String> {
    let architecture_count = read_u32(bytes, 4, endianness)? as usize;
    if architecture_count == 0 || architecture_count > 64 {
        return Err(format!(
            "QueryPlanInterop universal Mach-O has invalid architecture count {architecture_count}"
        ));
    }
    let required_length = 8usize
        .checked_add(architecture_count.saturating_mul(entry_size))
        .ok_or_else(|| "QueryPlanInterop universal Mach-O header is too large".to_string())?;
    if bytes.len() < required_length {
        return Err("QueryPlanInterop universal Mach-O header is truncated".to_string());
    }

    // Skip CPU types we don't know: only the slice for the Cargo target matters.
    let mut architectures = Vec::with_capacity(architecture_count);
    for index in 0..architecture_count {
        let cpu_type = read_u32(bytes, 8 + index * entry_size, endianness)?;
        if let Ok(architecture) = mach_o_architecture(cpu_type) {
            if !architectures.contains(&architecture) {
                architectures.push(architecture);
            }
        }
    }
    if architectures.is_empty() {
        return Err(
            "QueryPlanInterop universal Mach-O contains no supported architecture".to_string(),
        );
    }
    Ok(architectures)
}

/// Maps a Mach-O CPU type number to a `BinaryArchitecture`.
fn mach_o_architecture(cpu_type: u32) -> Result<BinaryArchitecture, String> {
    match cpu_type {
        7 => Ok(BinaryArchitecture::X86),
        0x0100_0007 => Ok(BinaryArchitecture::X86_64),
        12 => Ok(BinaryArchitecture::Arm),
        0x0100_000c => Ok(BinaryArchitecture::Aarch64),
        _ => Err(format!(
            "QueryPlanInterop library has unsupported Mach-O CPU type 0x{cpu_type:08x}"
        )),
    }
}

/// The byte order of numbers in a file header.
#[derive(Clone, Copy)]
enum Endianness {
    Little,
    Big,
}

/// Reads a 2-byte number at `offset`.
fn read_u16(bytes: &[u8], offset: usize, endianness: Endianness) -> Result<u16, String> {
    let value: [u8; 2] = bytes
        .get(offset..offset + 2)
        .ok_or_else(|| "QueryPlanInterop binary header is truncated".to_string())?
        .try_into()
        .expect("slice length is checked");
    Ok(match endianness {
        Endianness::Little => u16::from_le_bytes(value),
        Endianness::Big => u16::from_be_bytes(value),
    })
}

/// Reads a 4-byte number at `offset`.
fn read_u32(bytes: &[u8], offset: usize, endianness: Endianness) -> Result<u32, String> {
    let value: [u8; 4] = bytes
        .get(offset..offset + 4)
        .ok_or_else(|| "QueryPlanInterop binary header is truncated".to_string())?
        .try_into()
        .expect("slice length is checked");
    Ok(match endianness {
        Endianness::Little => u32::from_le_bytes(value),
        Endianness::Big => u32::from_be_bytes(value),
    })
}

#[cfg(test)]
mod tests {
    //! Checks the header readers with hand-made bytes, so no real library is
    //! needed for each CPU.

    use super::*;

    /// The smallest Windows PE header for `machine`.
    fn pe_file(machine: u16) -> Vec<u8> {
        let mut bytes = vec![0; 0x86];
        bytes[..2].copy_from_slice(b"MZ");
        bytes[0x3c..0x40].copy_from_slice(&0x80u32.to_le_bytes());
        bytes[0x80..0x84].copy_from_slice(b"PE\0\0");
        bytes[0x84..0x86].copy_from_slice(&machine.to_le_bytes());
        bytes
    }

    /// The smallest Linux ELF header. `class` is 1 for 32-bit or 2 for 64-bit;
    /// `byte_order` is 1 for little-endian or 2 for big-endian.
    fn elf_file(class: u8, byte_order: u8, machine: u16) -> Vec<u8> {
        let mut bytes = vec![0; 20];
        bytes[..4].copy_from_slice(b"\x7fELF");
        bytes[4] = class;
        bytes[5] = byte_order;
        let machine = if byte_order == 2 {
            machine.to_be_bytes()
        } else {
            machine.to_le_bytes()
        };
        bytes[18..20].copy_from_slice(&machine);
        bytes
    }

    #[test]
    fn detects_pe_x86_64() {
        let bytes = pe_file(0x8664);
        assert_eq!(
            detect_architectures(&bytes, "windows").unwrap(),
            vec![BinaryArchitecture::X86_64]
        );
    }

    #[test]
    fn detects_big_endian_elf_aarch64() {
        let bytes = elf_file(2, 2, 183);
        assert_eq!(
            detect_architectures(&bytes, "linux").unwrap(),
            vec![BinaryArchitecture::Aarch64]
        );
    }

    #[test]
    fn detects_thin_mach_o_x86_64() {
        let mut bytes = vec![0; 8];
        bytes[..4].copy_from_slice(&[0xcf, 0xfa, 0xed, 0xfe]);
        bytes[4..8].copy_from_slice(&0x0100_0007u32.to_le_bytes());

        assert_eq!(
            detect_architectures(&bytes, "macos").unwrap(),
            vec![BinaryArchitecture::X86_64]
        );
    }

    #[test]
    fn detects_universal_mach_o_architectures() {
        let mut bytes = vec![0; 72];
        bytes[..4].copy_from_slice(&[0xca, 0xfe, 0xba, 0xbf]);
        bytes[4..8].copy_from_slice(&2u32.to_be_bytes());
        bytes[8..12].copy_from_slice(&0x0100_0007u32.to_be_bytes());
        bytes[40..44].copy_from_slice(&0x0100_000cu32.to_be_bytes());

        assert_eq!(
            detect_architectures(&bytes, "macos").unwrap(),
            vec![BinaryArchitecture::X86_64, BinaryArchitecture::Aarch64]
        );
    }

    #[test]
    fn universal_mach_o_skips_unknown_slices() {
        // PowerPC (18) is unknown; the ARM64 slice is still found.
        let mut bytes = vec![0; 48];
        bytes[..4].copy_from_slice(&[0xca, 0xfe, 0xba, 0xbe]);
        bytes[4..8].copy_from_slice(&2u32.to_be_bytes());
        bytes[8..12].copy_from_slice(&18u32.to_be_bytes());
        bytes[28..32].copy_from_slice(&0x0100_000cu32.to_be_bytes());
        assert_eq!(
            detect_architectures(&bytes, "macos").unwrap(),
            vec![BinaryArchitecture::Aarch64]
        );

        bytes[28..32].copy_from_slice(&18u32.to_be_bytes());
        assert!(detect_architectures(&bytes, "macos").is_err());
    }

    #[test]
    fn detects_little_endian_elf_x86_64() {
        let bytes = elf_file(2, 1, 62);
        assert_eq!(
            detect_architectures(&bytes, "linux").unwrap(),
            vec![BinaryArchitecture::X86_64]
        );
    }

    #[test]
    fn validates_binary_against_cargo_target_architecture() {
        let bytes = pe_file(0x8664);
        let path =
            std::env::temp_dir().join(format!("query-plan-binary-test-{}", std::process::id()));
        fs::write(&path, bytes).unwrap();

        validate_binary_architecture(&path, "windows", "x86_64", "64").unwrap();
        let error = validate_binary_architecture(&path, "windows", "aarch64", "64").unwrap_err();
        assert!(error.contains("not the Cargo target aarch64"));

        fs::remove_file(path).unwrap();
    }

    #[test]
    fn rejects_elf_pointer_width_mismatch() {
        let bytes = elf_file(1, 1, 62);
        let path =
            std::env::temp_dir().join(format!("query-plan-elf-class-test-{}", std::process::id()));
        fs::write(&path, bytes).unwrap();

        let error = validate_binary_architecture(&path, "linux", "x86_64", "64").unwrap_err();
        assert!(error.contains("ELFCLASS32"));

        fs::remove_file(path).unwrap();
    }
}
