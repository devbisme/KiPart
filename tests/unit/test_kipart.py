import pytest
import pandas as pd
import csv
import os
import subprocess
from simp_sexp import Sexp

from kipart.kipart import (
    text_width,
    parse_mixed_string,
    extract_symbols_from_lib,
    symbol_to_csv_rows,
    read_row_file,
    read_symbol_rows,
    rows_to_symbol,
    add_quotes,
    rmv_quotes,
    row_file_to_symbol_lib_file,
    symbol_lib_file_to_csv_file,
    create_empty_symbol_lib,
    merge_symbol_libs,
    GRID_SPACING,
    LR_SEPARATION,
    SIDE_CLEARANCE,
)
from kipart.random_symbol import create_random_symbol_lib
from .compare_symbols import (
    compare_symbol_pins,
    symbols_are_equal,
    symbol_libs_are_equal,
)


def test_get_text_bounding_box():
    """Test text bounding box calculation."""
    # Test default font size (1.27 mm)
    width = text_width("TEST")
    assert width == pytest.approx(4 * 1.27 * 0.9)  # 4 chars * 0.9 * font_size

    # Test custom font size
    width = text_width("ABC", font_size=2.0)
    assert width == pytest.approx(3 * 2.0 * 0.9)


def test_parse_mixed_string():
    """Test mixed alphanumeric string parsing for sorting."""
    # Test numeric and alphanumeric strings
    assert parse_mixed_string("10") == (chr(0), 10)
    assert parse_mixed_string("A1") == ("A", 1)
    assert parse_mixed_string("PIN10B") == ("PIN", 10, "B")
    assert parse_mixed_string("*") == (chr(0x10FFFF), float("inf"))

    # Test sorting behavior
    strings = ["A1", "A10", "B2", "10"]
    sorted_strings = sorted(strings, key=parse_mixed_string)
    assert sorted_strings == ["10", "A1", "A10", "B2"]


def test_extract_symbols_from_lib(tmp_path):
    """Test extracting parts from a KiCad symbol library."""
    # Create a sample .kicad_sym file
    content = """
    (kicad_symbol_lib
      (version 20241209)
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" (rectangle))
      )
      (symbol "part2"
        (property "Reference" "U")
        (symbol "part2_1_1" (rectangle))
      )
    )
    """
    file_path = tmp_path / "test.kicad_sym"
    with open(file_path, "w") as f:
        f.write(content)

    with open(file_path) as f:
        parts = extract_symbols_from_lib(f.read())

    assert len(parts) == 2
    assert parts[0][0] == "symbol" and parts[0][1] == "part1"
    assert parts[1][0] == "symbol" and parts[1][1] == "part2"

    # Test invalid S-expression
    parts = extract_symbols_from_lib(["(invalid)"])
    assert parts == []


def test_symbol_to_csv_rows():
    """Test converting a symbol S-expression to CSV rows."""
    sexp = """
    (symbol "my_part"
      (property "Reference" "U")
      (property "Value" "my_part")
      (symbol "my_part_1_1"
        (rectangle
          (start 10.16 6.35)
          (end 20.32 -6.35)
        )
        (pin input line
          (at 5.08 0.00 0)
          (length 5.08)
          (name "P1")
          (number "1")
        )
        (pin output line
          (at 25.40 0.00 180)
          (length 5.08)
          (name "P2" (effects (hidden yes)))
          (number "2" (effects (hidden yes)))
        )
      )
    )
    """
    expected_rows = [
        ["my_part", ""],
        ["Reference:", "U"],
        ["Value:", "my_part"],
        ["pin", "name", "type", "side", "unit", "style", "hidden"],
        ["1", "P1", "input", "left", "1", "line", "no"],
        ["2", "P2", "output", "right", "1", "line", "yes"],
    ]
    rows = symbol_to_csv_rows(Sexp(sexp))
    assert rows == expected_rows


def test_open_row_file(tmp_path):
    """Test reading CSV and Excel files."""
    # Test CSV
    csv_content = "my_part,\nReference:,U\npin,name\n1,P1"
    csv_path = tmp_path / "test.csv"
    with open(csv_path, "w") as f:
        f.write(csv_content)

    rows = read_row_file(csv_path)
    assert rows == [["my_part", ""], ["Reference:", "U"], ["pin", "name"], ["1", "P1"]]

    # Test Excel
    df = pd.DataFrame(
        [["my_part", ""], ["Reference:", "U"], ["pin", "name"], ["1", "P1"]]
    )
    excel_path = tmp_path / "test.xlsx"
    df.to_excel(excel_path, index=False, header=False)

    rows = read_row_file(excel_path)
    assert rows == [["my_part", ""], ["Reference:", "U"], ["pin", "name"], ["1", "P1"]]

    # Test invalid extension
    with pytest.raises(ValueError, match="Unsupported file extension"):
        read_row_file(tmp_path / "test.txt")


def test_read_symbol_rows():
    """Test grouping CSV rows into symbols."""
    rows = [
        ["part1", ""],
        ["Reference:", "U"],
        ["pin", "name"],
        ["1", "P1"],
        [],
        ["part2", ""],
        ["pin", "name"],
        ["2", "P2"],
    ]
    symbols = read_symbol_rows(rows)
    assert len(symbols) == 2
    assert symbols[0] == [
        ["part1", ""],
        ["Reference:", "U"],
        ["pin", "name"],
        ["1", "P1"],
    ]
    assert symbols[1] == [["part2", ""], ["pin", "name"], ["2", "P2"]]

    # Test empty input
    with pytest.raises(ValueError, match="No valid symbols found"):
        read_symbol_rows([])


def test_rows_to_symbol():
    """Test generating a symbol S-expression from CSV rows."""
    symbol_rows = [
        ["my_part", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "P1", "input", "left"],
        ["2", "P2", "output", "right"],
    ]
    symbol = rows_to_symbol(symbol_rows, sort_by="num")
    add_quotes(symbol)
    sexp_str = str(symbol)
    assert '(symbol "my_part"' in sexp_str
    assert '(property "Reference" "U"' in sexp_str
    assert "(pin input line" in sexp_str
    assert "(pin output line" in sexp_str
    assert '(name "P1"' in sexp_str
    assert '(name "P2"' in sexp_str

    # Test invalid part name
    with pytest.raises(ValueError, match="Invalid part name"):
        rows_to_symbol([["", ""], ["pin", "name"], ["1", "P1"]])


def test_row_file_to_symbol_lib_file(tmp_path):
    """Test generating a KiCad symbol library from a CSV file."""
    # Create a sample CSV file
    csv_content = """my_part,
Reference:,U
Value:,my_part
pin,name,type,side
1,P1,input,left
2,P2,output,right
"""
    csv_path = tmp_path / "test.csv"
    with open(csv_path, "w") as f:
        f.write(csv_content)

    output_path = tmp_path / "output.kicad_sym"
    result = row_file_to_symbol_lib_file(csv_path, symbol_lib_file=output_path)

    assert os.path.exists(result)
    with open(result) as f:
        content = f.read()
        assert "(kicad_symbol_lib" in content
        assert '(symbol "my_part"' in content
        assert "(pin input line" in content
        assert "(pin output line" in content

    # Test overwrite protection
    with pytest.raises(ValueError, match="Output file.*already exists"):
        row_file_to_symbol_lib_file(
            csv_path, symbol_lib_file=output_path, overwrite=False
        )


def test_kipart_cli(tmp_path):
    """Test the kipart.py command-line interface."""
    # Create a sample CSV file
    csv_content = """my_part,
Reference:,U
pin,name,type,side
1,P1,input,left
"""
    csv_path = tmp_path / "test.csv"
    with open(csv_path, "w") as f:
        f.write(csv_content)

    output_path = tmp_path / "output.kicad_sym"

    # Test successful run
    result = subprocess.run(
        ["kipart", str(csv_path), "-o", str(output_path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert f"Created symbol library {output_path}" in result.stdout
    assert os.path.exists(output_path)

    # Test invalid input
    result = subprocess.run(
        ["kipart", str(tmp_path / "invalid.txt")], capture_output=True, text=True
    )
    assert "Error: Failed while processing" in result.stdout
    assert result.returncode != 0  # Script continues after error


def test_library_to_csv(tmp_path):
    """Test converting a KiCad symbol library to CSV."""
    # Create a sample .kicad_sym file
    kicad_sym_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kipart")
      (symbol "my_part"
        (property "Reference" "U")
        (property "Value" "my_part")
        (symbol "my_part_1_1"
          (rectangle
            (start 10.16 6.35)
            (end 20.32 -6.35)
          )
          (pin input line
            (at 5.08 0.00 0)
            (length 5.08)
            (name "P1")
            (number "1")
          )
        )
      )
      (symbol "part2"
        (property "Reference" "U")
        (property "Value" "part2")
        (symbol "part2_1_1"
          (rectangle
            (start 10.16 6.35)
            (end 20.32 -6.35)
          )
          (pin output line
            (at 5.08 0.00 0)
            (length 5.08)
            (name "OUT")
            (number "1")
          )
        )
      )
    )
    """
    kicad_sym_path = tmp_path / "test.kicad_sym"
    with open(kicad_sym_path, "w") as f:
        f.write(kicad_sym_content)

    output_path = tmp_path / "output.csv"
    result = symbol_lib_file_to_csv_file(kicad_sym_path, csv_file=output_path)

    assert os.path.exists(result)
    expected_rows = [
        ["my_part", ""],
        ["Reference:", "U"],
        ["Value:", "my_part"],
        ["pin", "name", "type", "side", "unit", "style", "hidden"],
        ["1", "P1", "input", "left", "1", "line", "no"],
        [],
        ["part2", ""],
        ["Reference:", "U"],
        ["Value:", "part2"],
        ["pin", "name", "type", "side", "unit", "style", "hidden"],
        ["1", "OUT", "output", "left", "1", "line", "no"],
    ]
    with open(output_path) as f:
        reader = csv.reader(f)
        rows = list(reader)
        assert rows == expected_rows

    # Test invalid file
    with pytest.raises(FileNotFoundError):
        symbol_lib_file_to_csv_file(tmp_path / "nonexistent.kicad_sym")

    # Test overwrite protection
    with pytest.raises(ValueError, match="Output file.*already exists"):
        symbol_lib_file_to_csv_file(
            kicad_sym_path, csv_file=output_path, overwrite=False
        )


def test_kilib2csv_cli(tmp_path):
    """Test the kilib2csv.py command-line interface."""
    # Create a sample .kicad_sym file
    kicad_sym_content = """
    (kicad_symbol_lib
      (version 20241209)
      (symbol "my_part"
        (property "Reference" "U")
        (symbol "my_part_1_1"
          (rectangle
            (start 10.16 6.35)
            (end 20.32 -6.35)
          )
          (pin input line
            (at 5.08 0.00 0)
            (length 5.08)
            (name "P1")
            (number "1")
          )
        )
      )
    )
    """
    kicad_sym_path = tmp_path / "test.kicad_sym"
    with open(kicad_sym_path, "w") as f:
        f.write(kicad_sym_content)

    output_path = tmp_path / "output.csv"

    # Test successful run
    result = subprocess.run(
        ["kilib2csv", str(kicad_sym_path), "-o", str(output_path)],
        capture_output=True,
        text=True,
    )
    print(result.stdout)
    print(result.stderr)
    assert result.returncode == 0
    assert f"Generated {output_path}" in result.stdout
    assert os.path.exists(output_path)

    # Test invalid input
    result = subprocess.run(
        ["kilib2csv", str(tmp_path / "invalid.txt")], capture_output=True, text=True
    )
    assert result.returncode != 0  # Script continues after error
    assert "Error processing" in result.stdout


def test_create_empty_symbol_lib():
    """Test creation of an empty symbol library."""
    lib = create_empty_symbol_lib()

    # Check that it's a valid Sexp with the expected structure
    assert isinstance(lib, Sexp)
    assert lib[0] == "kicad_symbol_lib"

    # Check that it has the required attributes
    has_version = False
    has_generator = False
    has_generator_version = False

    for item in lib:
        if isinstance(item, list):
            if item[0] == "version":
                has_version = True
                assert item[1] == "20241209"
            elif item[0] == "generator":
                has_generator = True
                assert item[1] == "kicad_symbol_editor"
            elif item[0] == "generator_version":
                has_generator_version = True
                assert item[1] == "8.0"

    assert has_version
    assert has_generator
    assert has_generator_version

    # Check that it has no symbols yet
    symbols = extract_symbols_from_lib(lib)
    assert len(symbols) == 0


def test_merge_symbol_libs(tmp_path):
    """Test merging two symbol libraries."""
    # Create two libraries with some symbols
    lib1_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (generator_version 8.0)
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" (rectangle))
      )
      (symbol "common_part"
        (property "Reference" "U")
        (symbol "common_part_1_1" (rectangle))
      )
    )
    """

    lib2_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (generator_version 8.0)
      (symbol "part2"
        (property "Reference" "U")
        (symbol "part2_1_1" (rectangle))
      )
      (symbol "common_part"
        (property "Reference" "X")
        (symbol "common_part_1_1" (rectangle))
      )
    )
    """

    lib1 = Sexp(lib1_content)
    lib2 = Sexp(lib2_content)

    # Test merge with overwrite=False (should fail due to duplicate)
    with pytest.raises(ValueError, match="Cannot merge libraries.*common_part"):
        merged = merge_symbol_libs(lib1, lib2, overwrite=False)

    # Test merge with overwrite=True
    merged = merge_symbol_libs(lib1, lib2, overwrite=True)

    # Check that merged library has all symbols
    symbols = extract_symbols_from_lib(merged)
    symbol_names = [s[1] for s in symbols]

    assert len(symbols) == 3
    assert "part1" in symbol_names
    assert "part2" in symbol_names
    assert "common_part" in symbol_names

    # Verify that common_part from lib2 was used
    for symbol in symbols:
        if symbol[1] == "common_part":
            # Find the Reference property value
            for item in symbol:
                if (
                    isinstance(item, list)
                    and item[0] == "property"
                    and item[1] == "Reference"
                ):
                    assert item[2] == "X"  # Should be from lib2, not lib1


def test_scrunch_option():
    """Test the scrunch option for compressing pins under top/bottom rows."""
    symbol_rows = [
        ["my_part", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "P1", "input", "left"],
        ["2", "P2", "output", "right"],
        ["3", "P3", "input", "top"],
        ["4", "P4", "output", "bottom"],
    ]

    # Generate symbol with scrunch=False (default)
    normal_symbol = rows_to_symbol(symbol_rows, sort_by="num")

    # Generate symbol with scrunch=True
    scrunched_symbol = rows_to_symbol(symbol_rows, sort_by="num", scrunch=True)

    # Convert to strings for easier comparison
    normal_str = str(normal_symbol)
    scrunched_str = str(scrunched_symbol)

    # Both should have all pins
    assert normal_str.count("(pin ") == 4
    assert scrunched_str.count("(pin ") == 4

    # Extract the rectangle dimensions
    # In normal layout, left/right pins are side by side with top/bottom
    # In scrunched layout, left/right pins are underneath top/bottom

    # Helper function to extract rectangle coordinates from symbol string
    def get_rectangle_coords(symbol_str):
        import re

        rect_match = re.search(
            r"\(rectangle\s+\(start\s+([\-\d\.]+)\s+([\-\d\.]+)\)\s+\(end\s+([\-\d\.]+)\s+([\-\d\.]+)\)",
            symbol_str,
        )
        if rect_match:
            return [float(rect_match.group(i)) for i in range(1, 5)]
        return None

    normal_coords = get_rectangle_coords(normal_str)
    scrunched_coords = get_rectangle_coords(scrunched_str)

    assert normal_coords is not None
    assert scrunched_coords is not None

    # Extract width and height
    normal_width = abs(normal_coords[2] - normal_coords[0])
    normal_height = abs(normal_coords[3] - normal_coords[1])

    scrunched_width = abs(scrunched_coords[2] - scrunched_coords[0])
    scrunched_height = abs(scrunched_coords[3] - scrunched_coords[1])

    # Scrunched should be narrower and taller
    assert scrunched_width <= normal_width
    assert scrunched_height >= normal_height


def _geometry(symbol):
    """Return a symbol's first rectangle as (x0, y0, x1, y1) and its pins as (x, y, orientation)."""
    import re

    text = str(symbol)
    rect = re.search(
        r"\(rectangle\s+\(start\s+(\S+)\s+(\S+)\)\s+\(end\s+(\S+)\s+(\S+)\)", text
    )
    pins = re.findall(r"\(pin\s+\S+\s+\S+\s+\(at\s+(\S+)\s+(\S+)\s+(\d+)\)", text)
    return (
        tuple(float(v) for v in rect.groups()),
        [(float(x), float(y), int(o)) for x, y, o in pins],
    )


def _unit_rows(pins):
    """Build CSV rows for a one-unit part from (name, side) pairs."""
    rows = [["my_part", ""], ["Reference:", "U"], ["pin", "name", "type", "side"]]
    for num, (name, side) in enumerate(pins, 1):
        rows.append([str(num), name, "input", side])
    return rows


@pytest.mark.parametrize("scrunch", [False, True])
@pytest.mark.parametrize("ccw", [False, True])
def test_two_sided_unit_layout_is_unchanged(scrunch, ccw):
    """Units with pins on both left and right keep their layout."""
    rows = _unit_rows(
        [("A_LONG_PIN_NAME", "left"), ("SHORT", "right"), ("TOP", "top"), ("BOT", "bottom")]
    )
    rect, pins = _geometry(rows_to_symbol(rows, scrunch=scrunch, ccw=ccw))
    if scrunch:
        assert rect == pytest.approx((-19.05, -7.62, 19.05, 7.62))
        expected_pins = [(-22.86, -1.27, 0), (22.86, -1.27, 180), (0.0, 11.43, 270), (0.0, -11.43, 90)]
    else:
        assert rect == pytest.approx((-20.32, -6.35, 20.32, 6.35))
        expected_pins = [(-24.13, 0.0, 0), (24.13, 0.0, 180), (0.0, 10.16, 270), (0.0, -10.16, 90)]
    assert [(pytest.approx(x), pytest.approx(y), o) for x, y, o in expected_pins] == pins


@pytest.mark.parametrize("name_len", range(1, 31))
@pytest.mark.parametrize("side", ["left", "right"])
def test_one_sided_unit_has_no_empty_name_column(name_len, side):
    """A one-sided unit keeps a fixed margin, not a name column, on its empty side."""
    name = "N" * name_len
    two_sided, _ = _geometry(rows_to_symbol(_unit_rows([(name, "left"), (name, "right")])))
    (x0, _, x1, _), pins = _geometry(rows_to_symbol(_unit_rows([(name, side), (name, side)])))

    name_column = ((two_sided[2] - two_sided[0]) - LR_SEPARATION) / 2
    width = x1 - x0
    margin = width - name_column
    steps = round(width / GRID_SPACING)
    # The body stays centered on the origin and is an even number of grid steps wide.
    assert x0 == pytest.approx(-x1)
    assert steps % 2 == 0
    # The empty side gets side clearance plus the left/right separation, rounded
    # up by at most one grid step to keep the width even.
    minimum = SIDE_CLEARANCE + LR_SEPARATION
    assert minimum - 1e-6 <= margin <= minimum + GRID_SPACING + 1e-6
    # Pins still end on the body edge.
    for x, _, orientation in pins:
        if side == "left":
            assert orientation == 0 and x < x0
        else:
            assert orientation == 180 and x > x1


@pytest.mark.parametrize("scrunch", [False, True])
@pytest.mark.parametrize("ccw", [False, True])
@pytest.mark.parametrize("side", ["left", "right"])
def test_top_and_bottom_pins_stay_inside_one_sided_unit(side, ccw, scrunch):
    """Top and bottom pins fit within the narrower one-sided body."""
    rows = _unit_rows(
        [("A_LONG_PIN_NAME_1", side), ("A_LONG_PIN_NAME_2", side), ("T1", "top"),
         ("T2", "top"), ("B1", "bottom")]
    )
    (x0, _, x1, _), pins = _geometry(rows_to_symbol(rows, scrunch=scrunch, ccw=ccw))
    vertical = [x for x, _, orientation in pins if orientation in (90, 270)]
    assert len(vertical) == 3
    for x in vertical:
        assert x0 + SIDE_CLEARANCE - 1e-6 <= x <= x1 - SIDE_CLEARANCE + 1e-6


def test_bundle_option():
    """Test the bundle option for power pins."""
    symbol_rows = [
        ["my_part", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "GND", "power", "left"],
        ["2", "GND", "power", "left"],  # Same name, should be bundled
        ["3", "VCC", "power", "left"],
        ["4", "VCC", "power", "left"],  # Same name, should be bundled
        ["5", "SIG", "input", "left"],  # Different type, should not be bundled
        ["6", "SIG", "output", "right"],  # Different type, should not be bundled
        ["7", "SIG", "bidir", "right"],  # Different type, should not be bundled
        ["8", "GND", "power", "right"],
        ["9", "GND", "power", "right"],  # Same name, should be bundled
        ["10", "VCC", "power", "right"], # Only one, so no bundling
    ]

    # Generate symbol with bundle=False (default)
    normal_symbol = rows_to_symbol(symbol_rows, sort_by="num")

    # Generate symbol with bundle=True
    bundled_symbol = rows_to_symbol(symbol_rows, sort_by="num", bundle=True)

    # Convert to strings for easier comparison
    normal_str = str(normal_symbol)
    bundled_str = str(bundled_symbol)

    # Normal should have 10 pins
    assert normal_str.count("(pin ") == 10

    # Bundled should have fewer visible pins (7 pins - one for each GND, VCC on each side and 3 non-power pins)
    # But we need to check carefully since the S-expression might have other 'pin' instances
    # Let's count visible pins (ones without hide)

    # Check that non-power pins don't get bundled
    assert bundled_str.count("(pin input ") == 1
    assert bundled_str.count("(pin output ") == 1
    assert bundled_str.count("(pin bidirectional ") == 1

    # Check that power pins get bundled
    power_pins_count = 0
    power_in_indexes = [
        i
        for i, char in enumerate(bundled_str)
        if bundled_str[i : i + 11] == "(pin power_"
    ]
    for idx in power_in_indexes:
        if (
            "(hide yes)" not in bundled_str[idx : idx + 100]
        ):  # If no hide within reasonable distance
            power_pins_count += 1

    # Should have just one visible power_in pin for each group (GND and VCC) on each side
    assert power_pins_count == 4


def test_row_file_to_symbol_lib_file_with_merge(tmp_path):
    """Test merging behavior when overwriting existing library."""
    # Create a sample CSV file with two parts
    csv_content = """part1,
Reference:,U
pin,name,type,side
1,P1,input,left

part2,
Reference:,U
pin,name,type,side
1,P2,output,right
"""
    csv_path = tmp_path / "test.csv"
    with open(csv_path, "w") as f:
        f.write(csv_content)

    # Create an initial library
    output_path = tmp_path / "output.kicad_sym"
    row_file_to_symbol_lib_file(csv_path, symbol_lib_file=output_path)

    # Create a CSV with a third part and an updated part1
    csv_content2 = """part1,
Reference:,X
pin,name,type,side
1,P1_MODIFIED,input,left

part3,
Reference:,U
pin,name,type,side
1,P3,input,top
"""
    csv_path2 = tmp_path / "test2.csv"
    with open(csv_path2, "w") as f:
        f.write(csv_content2)

    # Update the library with overwrite=True to test merge
    row_file_to_symbol_lib_file(csv_path2, symbol_lib_file=output_path, overwrite=True, merge=True)

    # Read the resulting library
    with open(output_path) as f:
        content = f.read()

    # All three parts should be in the library
    lib = Sexp(content)
    symbols = extract_symbols_from_lib(lib)
    symbol_names = [s[1] for s in symbols]

    assert len(symbols) == 3
    assert "part1" in symbol_names
    assert "part2" in symbol_names
    assert "part3" in symbol_names

    # part1 should have the updated reference (X instead of U)
    for symbol in symbols:
        if symbol[1] == "part1":
            for item in symbol:
                if (
                    isinstance(item, list)
                    and item[0] == "property"
                    and item[1] == "Reference"
                ):
                    assert item[2] == "X"  # Should be updated to X


def test_symbols_are_equal():
    """Test the symbols_are_equal function with various symbol configurations."""
    # Create test symbols with different property and pin orderings
    symbol1_str = """
    (symbol "test_part"
      (in_bom yes)
      (on_board yes)
      (property "Reference" "U")
      (property "Value" "test_part")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2"))
      )
    )
    """

    # Same symbol with properties, pins, and units in different order
    symbol2_str = """
    (symbol "test_part"
      (property "Value" "test_part")
      (property "Reference" "U")
      (on_board yes)
      (in_bom yes)
      (symbol "test_part_1_1"
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2"))
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
      )
    )
    """

    # Symbol with different property value (should not be equal)
    symbol3_str = """
    (symbol "test_part"
      (in_bom yes)
      (on_board yes)
      (property "Reference" "R")  # Changed from U to R
      (property "Value" "test_part")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2"))
      )
    )
    """

    # Symbol with different pin properties (should not be equal)
    symbol4_str = """
    (symbol "test_part"
      (in_bom yes)
      (on_board yes)
      (property "Reference" "U")
      (property "Value" "test_part")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "INPUT") (number "1"))  # Changed name
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2"))
      )
    )
    """

    # Symbol with different pin position (should not be equal)
    symbol5_str = """
    (symbol "test_part"
      (in_bom yes)
      (on_board yes)
      (property "Reference" "U")
      (property "Value" "test_part")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 2 0) (length 5) (name "IN") (number "1"))  # Changed Y position
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2"))
      )
    )
    """

    # Symbol with multiple units in different order (should be equal)
    symbol6_str = """
    (symbol "multi_unit"
      (property "Reference" "U")
      (property "Value" "multi_unit")
      (symbol "multi_unit_1_1"
        (rectangle (start -5 -5) (end 5 5))
        (pin input line (at -10 0 0) (length 5) (name "IN1") (number "1"))
      )
      (symbol "multi_unit_2_1"
        (rectangle (start -5 -5) (end 5 5))
        (pin output line (at 10 0 180) (length 5) (name "OUT1") (number "2"))
      )
    )
    """

    symbol7_str = """
    (symbol "multi_unit"
      (property "Reference" "U")
      (property "Value" "multi_unit")
      (symbol "multi_unit_2_1"
        (rectangle (start -5 -5) (end 5 5))
        (pin output line (at 10 0 180) (length 5) (name "OUT1") (number "2"))
      )
      (symbol "multi_unit_1_1"
        (rectangle (start -5 -5) (end 5 5))
        (pin input line (at -10 0 0) (length 5) (name "IN1") (number "1"))
      )
    )
    """

    # Parse all symbols
    symbol1 = Sexp(symbol1_str)
    symbol2 = Sexp(symbol2_str)
    symbol3 = Sexp(symbol3_str)
    symbol4 = Sexp(symbol4_str)
    symbol5 = Sexp(symbol5_str)
    symbol6 = Sexp(symbol6_str)
    symbol7 = Sexp(symbol7_str)

    # Test equality
    assert symbols_are_equal(symbol1, symbol2) == True
    assert symbols_are_equal(symbol1, symbol3) == False  # Different property value
    assert symbols_are_equal(symbol1, symbol4) == False  # Different pin name
    assert symbols_are_equal(symbol1, symbol5) == False  # Different pin position
    assert symbols_are_equal(symbol6, symbol7) == True  # Units in different order

    # Test with generated symbols
    symbol_rows = [
        ["test_gen", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "IN", "input", "left"],
        ["2", "OUT", "output", "right"],
    ]

    gen_symbol1 = rows_to_symbol(symbol_rows, sort_by="num")
    gen_symbol2 = rows_to_symbol(
        symbol_rows, sort_by="name"
    )  # Different sort but same content
    add_quotes(gen_symbol1)
    add_quotes(gen_symbol2)

    assert symbols_are_equal(gen_symbol1, gen_symbol2) == True


def test_compare_symbol_pins_reports_differences():
    """Test that pin comparisons report mismatched names, alternates, types, and missing pins."""
    symbol1_str = """
    (symbol "test_part"
      (property "Reference" "U")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        (pin output line (at 15 0 180) (length 5) (name "OUT") (number "2") (alternate "OUT_ALT" output line))
        (pin output line (at 20 0 180) (length 5) (name "OUT2") (number "4"))
      )
    )
    """

    symbol2_str = """
    (symbol "test_part"
      (property "Reference" "U")
      (symbol "test_part_1_1"
        (rectangle (start -10 -5) (end 10 5))
        (pin input line (at -15 0 0) (length 5) (name "INPUT") (number "1") (alternate "ALT_IN" input line))
        (pin bidirectional line (at 15 0 180) (length 5) (name "OUT") (number "2") (alternate "OUT_ALT" output line))
        (pin output line (at 20 0 180) (length 5) (name "OUT3") (number "3"))
      )
    )
    """

    symbol1 = Sexp(symbol1_str)
    symbol2 = Sexp(symbol2_str)

    reports = compare_symbol_pins(symbol1, symbol2)

    assert any("pin 1" in report and "name" in report for report in reports)
    assert any("pin 1" in report and "alternate" in report for report in reports)
    assert any("pin 4" in report and "missing" in report for report in reports)
    assert any("pin 3" in report and "missing" in report for report in reports)
    assert any("pin 2" in report and "type" in report for report in reports)


def test_symbol_libs_are_equal():
    """Test the symbol_libs_are_equal function with various library configurations."""
    # Create test libraries with the same symbols in different orders
    lib1_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" 
          (rectangle (start -10 -5) (end 10 5))
          (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        )
      )
      (symbol "part2"
        (property "Reference" "R")
        (symbol "part2_1_1" 
          (rectangle (start -5 -5) (end 5 5))
          (pin passive line (at -10 0 0) (length 5) (name "P1") (number "1"))
        )
      )
    )
    """

    # Same library with symbols in different order
    lib2_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (symbol "part2"
        (property "Reference" "R")
        (symbol "part2_1_1" 
          (rectangle (start -5 -5) (end 5 5))
          (pin passive line (at -10 0 0) (length 5) (name "P1") (number "1"))
        )
      )
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" 
          (rectangle (start -10 -5) (end 10 5))
          (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        )
      )
    )
    """

    # Library with different symbol properties (should not be equal)
    lib3_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" 
          (rectangle (start -10 -5) (end 10 5))
          (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        )
      )
      (symbol "part2"
        (property "Reference" "D")
        (symbol "part2_1_1" 
          (rectangle (start -5 -5) (end 5 5))
          (pin passive line (at -10 0 0) (length 5) (name "P1") (number "1"))
        )
      )
    )
    """

    # Library with a different symbol name (should not be equal)
    lib4_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" 
          (rectangle (start -10 -5) (end 10 5))
          (pin input line (at -15 0 0) (length 5) (name "IN") (number "1"))
        )
      )
      (symbol "part3"
        (property "Reference" "R")
        (symbol "part3_1_1" 
          (rectangle (start -5 -5) (end 5 5))
          (pin passive line (at -10 0 0) (length 5) (name "P1") (number "1"))
        )
      )
    )
    """

    # Library with different pin in a symbol (should not be equal)
    lib5_content = """
    (kicad_symbol_lib
      (version 20241209)
      (generator "kicad_symbol_editor")
      (symbol "part1"
        (property "Reference" "U")
        (symbol "part1_1_1" 
          (rectangle (start -10 -5) (end 10 5))
          (pin input line (at -15 0 0) (length 5) (name "INPUT") (number "1"))
        )
      )
      (symbol "part2"
        (property "Reference" "R")
        (symbol "part2_1_1" 
          (rectangle (start -5 -5) (end 5 5))
          (pin passive line (at -10 0 0) (length 5) (name "P1") (number "1"))
        )
      )
    )
    """

    # Parse the libraries
    lib1 = Sexp(lib1_content)
    lib2 = Sexp(lib2_content)
    lib3 = Sexp(lib3_content)
    lib4 = Sexp(lib4_content)
    lib5 = Sexp(lib5_content)

    # Test equality
    assert (
        symbol_libs_are_equal(lib1, lib1) == True
    )  # Same library should be equal to itself
    assert symbol_libs_are_equal(lib1, lib2) == True  # Same symbols in different order
    assert symbol_libs_are_equal(lib1, lib3) == False  # Different symbol property
    assert symbol_libs_are_equal(lib1, lib4) == False  # Different symbol name
    assert symbol_libs_are_equal(lib1, lib5) == False  # Different pin name

    # Test with generated symbols
    rows1 = [
        ["part1", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "IN1", "input", "left"],
        [],
        ["part2", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "IN2", "input", "left"],
    ]

    # Same symbols but in different order
    rows2 = [
        ["part2", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "IN2", "input", "left"],
        [],
        ["part1", ""],
        ["Reference:", "U"],
        ["pin", "name", "type", "side"],
        ["1", "IN1", "input", "left"],
    ]

    # Generate symbol libraries
    lib1_generated = create_empty_symbol_lib()
    lib2_generated = create_empty_symbol_lib()

    # Process each symbol for lib1
    symbol_row_groups1 = read_symbol_rows(rows1)
    for symbol_rows in symbol_row_groups1:
        symbol = rows_to_symbol(symbol_rows)
        lib1_generated.append(symbol)

    # Process each symbol for lib2
    symbol_row_groups2 = read_symbol_rows(rows2)
    for symbol_rows in symbol_row_groups2:
        symbol = rows_to_symbol(symbol_rows)
        lib2_generated.append(symbol)

    add_quotes(lib1_generated)
    add_quotes(lib2_generated)

    # Test if generated libraries are equal
    assert symbol_libs_are_equal(lib1_generated, lib2_generated) == True


def test_end_to_end_conversion(tmp_path):
    """
    Test end-to-end conversion from symbols to CSV and back to symbols.

    This test performs the following steps:
    1. Creates a library of 10 random symbols
    2. Saves the library to a .kicad_sym file
    3. Converts the .kicad_sym file to a CSV file
    4. Converts the CSV file back to a .kicad_sym file
    5. Loads the new .kicad_sym file
    6. Compares the original and new libraries for equality

    The test verifies that the conversion process is lossless and the resulting
    libraries contain the same symbols with the same properties.
    """

    # Step 1: Create a library with 10 random symbols
    random_symbols_1 = create_random_symbol_lib(10)

    # Step 2: Store the library to a file
    add_quotes(random_symbols_1)
    sym_file_1 = tmp_path / "random_symbols_1.kicad_sym"
    with open(sym_file_1, "w") as f:
        f.write(str(random_symbols_1))
    rmv_quotes(random_symbols_1)

    # Step 3: Convert to CSV
    csv_file = tmp_path / "random_symbols_2.csv"
    symbol_lib_file_to_csv_file(sym_file_1, csv_file=csv_file, overwrite=True)

    # Step 4: Convert CSV back to symbol library
    sym_file_2 = tmp_path / "random_symbols_2.kicad_sym"
    row_file_to_symbol_lib_file(csv_file, symbol_lib_file=sym_file_2, overwrite=True)

    # Step 5: Read back the converted symbol library
    with open(sym_file_2, "r") as f:
        random_symbols_2 = Sexp(f.read())

    # Step 6: Compare the libraries for equality
    assert symbol_libs_are_equal(
        random_symbols_1, random_symbols_2
    ), "Symbol libraries are not equivalent after round-trip conversion"

    # Additional verification: Check that all original symbols are in the new library
    symbols1 = extract_symbols_from_lib(random_symbols_1)
    symbols2 = extract_symbols_from_lib(random_symbols_2)
    assert len(symbols1) == len(
        symbols2
    ), f"Symbol count mismatch: {len(symbols1)} vs {len(symbols2)}"

    # Print some statistics about the test
    symbol_names = [s[1] for s in symbols1]
    print(f"Successfully performed round-trip conversion for {len(symbols1)} symbols:")
    for name in symbol_names:
        print(f"  - {name}")


def test_insert_spacers():
    """Test insertion of spacers for pins with leading asterisks."""
    from kipart.kipart import insert_spacers, DEFAULT_TYPE, DEFAULT_STYLE
    
    # Case 1: Test with pins containing leading asterisks
    pins = [
        {
            "number": "**1",  # Two spacers followed by pin 1
            "name": "TEST1",
            "unit": "1",
            "side": "left",
            "type": "input",
            "style": "line",
            "hidden": "no",
            "row_index": 0
        },
        {
            "number": "*2",   # One spacer followed by pin 2
            "name": "TEST2",
            "unit": "1",
            "side": "left",
            "type": "output",
            "style": "line",
            "hidden": "no",
            "row_index": 1
        },
        {
            "number": "3",    # No spacers
            "name": "TEST3",
            "unit": "1",
            "side": "left",
            "type": "bidirectional",
            "style": "line",
            "hidden": "no",
            "row_index": 2
        }
    ]
    
    expanded_pins = insert_spacers(pins)
    
    # Should have 6 pins now: 2 spacers + pin 1, 1 spacer + pin 2, and pin 3
    assert len(expanded_pins) == 6
    
    # Check that spacers are created correctly
    assert expanded_pins[0]["number"] == "*"
    assert expanded_pins[0]["name"] == ""
    assert expanded_pins[0]["unit"] == "1"  # Should inherit unit from first pin
    assert expanded_pins[0]["side"] == "left"  # Should inherit side from first pin
    
    assert expanded_pins[1]["number"] == "*"
    assert expanded_pins[1]["name"] == ""
    
    # Check that original pins have asterisks removed from numbers
    assert expanded_pins[2]["number"] == "1"
    assert expanded_pins[2]["name"] == "TEST1"
    
    assert expanded_pins[3]["number"] == "*"
    assert expanded_pins[3]["name"] == ""
    
    assert expanded_pins[4]["number"] == "2"
    assert expanded_pins[4]["name"] == "TEST2"
    
    assert expanded_pins[5]["number"] == "3"
    assert expanded_pins[5]["name"] == "TEST3"
    
    # Check that row_index values are sequential
    for i, pin in enumerate(expanded_pins):
        assert pin["row_index"] == i
    
    # Case 2: Test with a pin that is just asterisks (should be all spacers)
    pins = [
        {
            "number": "***",  # Three asterisks only
            "name": "SPACER",
            "unit": "1",
            "side": "left",
            "type": "input",
            "style": "line",
            "hidden": "no",
            "row_index": 0
        }
    ]
    
    expanded_pins = insert_spacers(pins)
    
    # Should have 3 spacer pins and no regular pins
    assert len(expanded_pins) == 3
    for pin in expanded_pins:
        assert pin["number"] == "*"
        assert pin["name"] == ""
    
    # Case 3: Test with empty input
    assert insert_spacers([]) == []


def test_bundle_pins():
    """Test bundling of power pins with the same name."""
    from kipart.kipart import bundle_pins
    
    # Case 1: Basic bundling of power pins
    pins = [
        {
            "number": "1",
            "name": "VCC",
            "unit": "1",
            "side": "left",
            "type": "power_in",
            "style": "line",
            "hidden": "no",
            "row_index": 0
        },
        {
            "number": "2",
            "name": "VCC",  # Same name as first pin
            "unit": "1",
            "side": "left",
            "type": "power_in",
            "style": "line",
            "hidden": "no",
            "row_index": 1
        },
        {
            "number": "3",
            "name": "GND",
            "unit": "1",
            "side": "left",
            "type": "power_in",
            "style": "line",
            "hidden": "no",
            "row_index": 2
        },
        {
            "number": "4",
            "name": "SIG",  # Not a power pin
            "unit": "1",
            "side": "right",
            "type": "input",
            "style": "line",
            "hidden": "no",
            "row_index": 3
        }
    ]
    
    bundled = bundle_pins(0, pins)
    
    # Should have 3 pins now: bundled VCC, GND, and SIG
    assert len(bundled) == 3
    
    # Find the bundled VCC pin
    vcc_pin = None
    for pin in bundled:
        if pin["name"] == "VCC[2]":  # Name should have count indicator
            vcc_pin = pin
            break
    
    assert vcc_pin is not None
    assert vcc_pin["type"] == "power_in"
    assert isinstance(vcc_pin["number"], list)
    assert len(vcc_pin["number"]) == 2
    assert "1" in vcc_pin["number"]
    assert "2" in vcc_pin["number"]
    
    # Check that GND pin is unchanged except for number becoming a list
    gnd_pin = None
    for pin in bundled:
        if pin["name"] == "GND":  # No count indicator (only one pin)
            gnd_pin = pin
            break
    
    assert gnd_pin is not None
    assert isinstance(gnd_pin["number"], list)
    assert len(gnd_pin["number"]) == 1
    assert gnd_pin["number"][0] == "3"
    
    # Check that non-power pin is unchanged
    sig_pin = None
    for pin in bundled:
        if pin["name"] == "SIG":
            sig_pin = pin
            break
    
    assert sig_pin is not None
    assert sig_pin["type"] == "input"
    assert sig_pin["number"] == "4"  # Not converted to a list
    
    # Case 2: Test with no power pins
    pins = [
        {
            "number": "1",
            "name": "SIG1",
            "unit": "1",
            "side": "left",
            "type": "input",
            "style": "line",
            "hidden": "no",
            "row_index": 0
        },
        {
            "number": "2",
            "name": "SIG2",
            "unit": "1",
            "side": "right",
            "type": "output",
            "style": "line",
            "hidden": "no",
            "row_index": 1
        }
    ]
    
    bundled = bundle_pins(0, pins)
    
    # Should have same number of pins, all unchanged
    assert len(bundled) == 2
    assert bundled[0]["name"] == "SIG1"
    assert bundled[0]["number"] == "1"
    assert bundled[1]["name"] == "SIG2"
    assert bundled[1]["number"] == "2"
    
    # Case 3: Test with empty input
    assert bundle_pins(0, []) == []


# ============================================================================
# Tests for spd2csv
# ============================================================================

from kipart.spd2csv import parse_spd_file, convert_spd_symbol, spd_to_csv
from pathlib import Path
from io import StringIO


class TestSpd2Csv:
    """Tests for SPD to CSV conversion."""

    def test_parse_simple_spd(self, tmp_path):
        """Test parsing a simple SPD file."""
        spd_content = """; Simple test
device testpart
left
i       vcc     1
o       gnd     2
"""
        f = tmp_path / "test.spd"
        f.write_text(spd_content)

        symbols = parse_spd_file(f)
        assert len(symbols) == 1
        assert symbols[0][0] == "device testpart"

    def test_parse_multiple_symbols(self, tmp_path):
        """Test parsing multiple symbols in one file."""
        spd_content = """; First device
device part1
left
i       a       1
; Second device
device part2 6 6
left
i       b       2
"""
        f = tmp_path / "test.spd"
        f.write_text(spd_content)

        symbols = parse_spd_file(f)
        assert len(symbols) == 2

    def test_parse_comments_semicolon(self, tmp_path):
        """Test parsing semicolon comments."""
        spd_content = """; This is a comment
device testpart
; Another comment
left
i       pin1    1
"""
        f = tmp_path / "test.spd"
        f.write_text(spd_content)

        symbols = parse_spd_file(f)
        assert len(symbols) == 1
        # Comments should be stripped
        assert symbols[0] == ["device testpart", "left", "i       pin1    1"]

    def test_parse_comments_dbl_slash(self, tmp_path):
        """Test parsing comments."""
        spd_content = """// Double-slash comment
device testpart
// A comment
; Another comment
left
i       pin1    1
"""
        f = tmp_path / "test.spd"
        f.write_text(spd_content)

        symbols = parse_spd_file(f)
        assert len(symbols) == 1
        # Comments should be stripped
        assert symbols[0] == ["device testpart", "left", "i       pin1    1"]

    def test_convert_simple_symbol(self):
        """Test converting a simple SDT symbol to CSV."""
        lines = ["device testpart", "left", "i       vcc     1", "right", "o       gnd     2"]
        csv_rows = convert_spd_symbol(lines)

        # Check part name
        assert csv_rows[0] == ["testpart", ""]
        # Check header
        assert csv_rows[1] == ["Pin", "Type", "Name", "Side", "Style", "Hidden"]
        # Check pins
        assert csv_rows[2] == ["1", "input", "vcc", "left", "line", "no"]
        assert csv_rows[3] == ["2", "output", "gnd", "right", "line", "no"]

    def test_convert_with_modifiers(self):
        """Test converting pins with style modifiers."""
        lines = [
            "device testpart", "left",
            "i*      inverted  1",      # inverted style
            "i>      clock     2",      # clock style
            "i-      hidden    3",      # hidden
            "i*>     inv_clk   4",      # inverted + clock
            "i       normal    5",      # normal
        ]
        csv_rows = convert_spd_symbol(lines)

        assert csv_rows[2] == ["1", "input", "inverted", "left", "inverted", "no"]
        assert csv_rows[3] == ["2", "input", "clock", "left", "clock", "no"]
        assert csv_rows[4] == ["3", "input", "hidden", "left", "line", "yes"]
        assert csv_rows[5] == ["4", "input", "inv_clk", "left", "inverted_clock", "no"]
        assert csv_rows[6] == ["5", "input", "normal", "left", "line", "no"]

    def test_convert_with_units(self):
        """Test converting multi-unit symbol."""
        lines = [
            "device testpart",
            "unit A",
            "left",
            "i       a       1",
            "unit B",
            "right",
            "o       b       2",
        ]
        csv_rows = convert_spd_symbol(lines)

        # Check header includes Unit column
        assert csv_rows[1] == ["Pin", "Type", "Name", "Side", "Style", "Hidden", "Unit"]
        # Check pins have unit
        assert csv_rows[2] == ["1", "input", "a", "left", "line", "no", "A"]
        assert csv_rows[3] == ["2", "output", "b", "right", "line", "no", "B"]

    def test_convert_no_unit_column_without_units(self):
        """Test that Unit column is omitted when no units are specified."""
        lines = ["device testpart", "left", "i       vcc     1"]
        csv_rows = convert_spd_symbol(lines)

        # Header should NOT have Unit column
        assert csv_rows[1] == ["Pin", "Type", "Name", "Side", "Style", "Hidden"]

    def test_incremental_pin_names_with_numeric_suffix(self):
        """Test that pin names increment when name ends with number."""
        lines = ["device testpart", "left", "i       a0      1 2 3"]
        csv_rows = convert_spd_symbol(lines)

        # Should create a0, a1, a2
        assert csv_rows[2] == ["1", "input", "a0", "left", "line", "no"]
        assert csv_rows[3] == ["2", "input", "a1", "left", "line", "no"]
        assert csv_rows[4] == ["3", "input", "a2", "left", "line", "no"]

    def test_same_pin_name_without_numeric_suffix(self):
        """Test that pin names stay same when name doesn't end with number."""
        lines = ["device testpart", "left", "b       bus     1 2 3"]
        csv_rows = convert_spd_symbol(lines)

        # All should have same name "bus"
        assert csv_rows[2] == ["1", "bidirectional", "bus", "left", "line", "no"]
        assert csv_rows[3] == ["2", "bidirectional", "bus", "left", "line", "no"]
        assert csv_rows[4] == ["3", "bidirectional", "bus", "left", "line", "no"]

    def test_spacer_pins(self, tmp_path):
        """Test that a '*' line creates a spacer pin."""
        lines = [
            "device testpart",
            "left",
            "i       vcc     1",
            "*",  # spacer
            "i       gnd     3",
        ]
        csv_rows = convert_spd_symbol(lines)

        # Should have a spacer pin (*)
        assert csv_rows[2] == ["1", "input", "vcc", "left", "line", "no"]
        assert csv_rows[3] == ["*", "", "", "left", "", ""]  # spacer
        assert csv_rows[4] == ["3", "input", "gnd", "left", "line", "no"]

    def test_multiple_spacer_pins(self):
        """Test the spacer forms that leave several pin positions empty."""
        spacer_row = ["*", "", "", "left", "", ""]

        for spacer in ("*", "*", "*"), ("***",), ("*3",), ("* 3",):
            lines = ["device testpart", "left", "i  vcc  1", *spacer, "i  gnd  3"]
            csv_rows = convert_spd_symbol(lines)

            # However it's written, it leaves three empty positions.
            assert csv_rows[3:6] == [spacer_row] * 3, spacer
            assert csv_rows[6] == ["3", "input", "gnd", "left", "line", "no"]

    def test_bad_spacer_pins(self):
        """Test that a spacer that can't be read is rejected."""
        def convert(spacer):
            return convert_spd_symbol(
                ["device testpart", "left", "i  vcc  1", spacer]
            )

        # A count and repeated asterisks together don't say how many are meant.
        with pytest.raises(ValueError, match="Ambiguous spacer"):
            convert("**2")

        with pytest.raises(ValueError, match="must be 1 or more"):
            convert("*0")

    def test_unrecognized_line(self):
        """Test that a line which is neither a directive nor a pin is rejected."""
        # A pin line without a pin number, and a misspelled side directive.
        for line in ("i       vcc", "lefft"):
            with pytest.raises(ValueError, match="Unrecognized line"):
                convert_spd_symbol(["device testpart", "left", line])

    def test_spd_to_csv_function(self, tmp_path):
        """Test the spd_to_csv convenience function."""
        spd_content = """; Test file
device mypart
left
i       pin1    1
"""
        csv_output = spd_to_csv(spd_content)

        # Should return CSV string
        assert "mypart" in csv_output
        assert "Pin,Type,Name,Side,Style,Hidden" in csv_output
        assert "pin1" in csv_output

    def test_pin_type_mapping(self):
        """Test that SDT pin types are correctly mapped to KiCad types."""
        test_cases = [
            ("p", "power_in"),
            ("po", "power_out"),
            ("i", "input"),
            ("o", "output"),
            ("b", "bidirectional"),
            ("t", "tri_state"),
            ("oc", "open_collector"),
            ("oe", "open_emitter"),
            ("pass", "passive"),
            ("f", "free"),
            ("u", "unspecified"),
            ("x", "no_connect"),
        ]

        for spd_type, expected_kicad in test_cases:
            lines = ["device test", "left", f"{spd_type}      testpin  1"]
            csv_rows = convert_spd_symbol(lines)
            assert csv_rows[2][1] == expected_kicad, f"Failed for SDT type {spd_type}"


    def test_inline_comment_keeps_urls(self):
        """Test that a '//' inside a value isn't mistaken for a comment."""
        lines = [
            "device testpart",
            "Datasheet: https://example.com/ds.pdf",
            "left",
            "i       vcc     1",
        ]
        csv_rows = convert_spd_symbol(lines)

        assert csv_rows[1] == ["Datasheet:", "https://example.com/ds.pdf", ""]

    def test_a_comma_in_a_property_survives_the_csv(self):
        """A property value holding a comma reaches the symbol whole.

        The CSV is what carries a property from SPD to kipart, so a value
        written into it unquoted splits into two fields and arrives as just the
        text before the comma. Nothing raises — the property is simply short —
        which is why this is worth pinning down.
        """
        description = "Single precision timer, DIP-8"
        csv_text = spd_to_csv(
            "\n".join(
                [
                    "device ne555",
                    f"Description: {description}",
                    "left",
                    "p       gnd     1",
                ]
            )
        )

        row = next(
            row
            for row in csv.reader(csv_text.splitlines())
            if row and row[0] == "Description:"
        )
        assert row[1] == description

        # And through to the symbol, which is where the loss was visible.
        symbol_lib = rows_to_symbol_lib(list(csv.reader(csv_text.splitlines())))
        symbol = next(item for item in symbol_lib if item[0] == "symbol")
        built = next(
            item
            for item in symbol
            if item[0] == "property" and item[1] == "Description"
        )
        assert built[2] == description


# ============================================================================
# Tests for kilib2spd
# ============================================================================

from kipart.kilib2spd import (
    pin_to_spd_fields,
    symbol_to_spd,
    symbol_lib_to_spd,
    symbol_lib_file_to_spd_file,
)
from kipart.kipart import rows_to_symbol_lib
from kipart.spd2csv import parse_spd_file, convert_spd_symbol
from kipart.compare_parts import compare_parts
from kipart.part import symbol_to_part


def spd_to_symbol_lib(spd, tmp_path):
    """Round-trip SPD text back into a symbol library the way the CLIs do."""
    spd_file = tmp_path / "roundtrip.spd"
    spd_file.write_text(spd)

    rows = []
    symbols = parse_spd_file(spd_file)
    for i, symbol_lines in enumerate(symbols):
        rows.extend(convert_spd_symbol(symbol_lines))
        if i < len(symbols) - 1:
            rows.append([])

    return rows_to_symbol_lib(rows)


class TestKilib2Spd:
    """Tests for KiCad symbol library to SPD conversion."""

    def test_pin_to_spd_fields(self):
        """Test that KiCad pin types and styles map back to SPD type fields."""
        assert pin_to_spd_fields("input", "line") == "i"
        assert pin_to_spd_fields("power_in", "line") == "p"
        assert pin_to_spd_fields("no_connect", "line") == "x"
        assert pin_to_spd_fields("input", "inverted") == "i!"
        assert pin_to_spd_fields("input", "inverted_clock") == "i!>"
        assert pin_to_spd_fields("output", "output_low") == "o_"
        assert pin_to_spd_fields("unspecified", "non_logic") == "u@"
        assert pin_to_spd_fields("input", "line", hidden=True) == "i-"

    def test_pin_to_spd_fields_drops_unusable_low(self):
        """Test that the 'low' modifier is dropped from non-input/output pins."""
        # SPD derives input_low/output_low from '_' plus the pin type, so the
        # modifier has no meaning on a passive pin.
        assert pin_to_spd_fields("passive", "input_low") == "pass"

    def test_symbol_to_spd(self, tmp_path):
        """Test converting a symbol into SPD text."""
        rows = [
            ["testpart", ""],
            ["Footprint:", "SOIC-8"],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "vcc", "power_in", "left", "line", "no"],
            ["2", "clk", "input", "left", "clock", "no"],
            ["3", "out", "output", "right", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert lines[0] == ["device", "testpart"]
        assert ["Footprint:", "SOIC-8"] in lines
        assert ["left"] in lines
        assert ["p", "vcc", "1"] in lines
        assert ["i>", "clk", "2"] in lines
        assert ["right"] in lines
        assert ["o", "out", "3"] in lines

    def test_spacers_reproduce_gaps(self, tmp_path):
        """Test that a gap between pins becomes a spacer in the SPD file."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "vcc", "power_in", "left", "line", "no"],
            ["*", "", "", "left", "", ""],
            ["2", "gnd", "power_in", "left", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))
        lines = [line.strip() for line in spd.splitlines() if line.strip()]

        # The spacer sits between the two pins.
        assert lines.index("*") == lines.index("p       vcc         1") + 1
        assert lines.index("*") == lines.index("p       gnd         2") - 1

    def test_compress_pins_onto_one_line(self):
        """Test that pins sharing a type and style are combined onto one line."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "a0", "input", "left", "line", "no"],
            ["2", "a1", "input", "left", "line", "no"],
            ["3", "a2", "input", "left", "line", "no"],
            ["4", "gnd", "power_in", "right", "line", "no"],
            ["5", "gnd", "power_in", "right", "line", "no"],
        ]
        symbol = rows_to_symbol(rows)
        lines = [line.split() for line in symbol_to_spd(symbol).splitlines() if line.strip()]

        # Incrementing names collapse to the first name of the run, and
        # identical names collapse to a single name shared by all the pins.
        assert ["i", "a0", "1", "2", "3"] in lines
        assert ["p", "gnd", "4", "5"] in lines

        # Without compression, every pin gets its own line.
        lines = [
            line.split()
            for line in symbol_to_spd(symbol, compress=False).splitlines()
            if line.strip()
        ]
        assert ["i", "a0", "1"] in lines
        assert ["i", "a1", "2"] in lines
        assert ["p", "gnd", "4"] in lines
        assert ["p", "gnd", "5"] in lines

    def test_long_names_stay_separate_from_pin_numbers(self):
        """Test that a name wider than its column doesn't run into the numbers."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "a_very_long_pin_name", "input", "left", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert ["i", "a_very_long_pin_name", "1"] in lines

    def test_alternate_pins(self):
        """Test that alternate pin functions re-use the pin number."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["10", "GPIO1", "bidirectional", "left", "line", "no"],
            ["10", "TX", "output", "left", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert ["b", "GPIO1", "10"] in lines
        assert ["o", "TX", "10"] in lines

    def test_units(self):
        """Test that multi-unit symbols get a unit directive per unit."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "unit", "style", "hidden"],
            ["1", "a", "input", "left", "A", "line", "no"],
            ["2", "b", "output", "right", "B", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert ["unit", "A"] in lines
        assert ["unit", "B"] in lines
        assert lines.index(["unit", "A"]) < lines.index(["i", "a", "1"])
        assert lines.index(["unit", "B"]) < lines.index(["o", "b", "2"])

    def test_default_properties_are_omitted(self):
        """Test that kipart's default property values aren't written out."""
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "vcc", "power_in", "left", "line", "no"],
        ]
        spd = symbol_to_spd(rows_to_symbol(rows))

        # Reference 'U' and Value 'testpart' are the defaults kipart supplies,
        # and the remaining properties are empty.
        assert "Reference:" not in spd
        assert "Value:" not in spd
        assert "Footprint:" not in spd

    def test_symbol_lib_to_spd_roundtrip(self, tmp_path):
        """Test that a library survives the trip out to SPD and back."""
        # Build the library from the example SPD file, since the .kicad_sym
        # examples are generated artifacts that aren't checked in.
        spd_file = Path(__file__).parent.parent / "examples" / "grabbag.spd"
        original = spd_to_symbol_lib(spd_file.read_text(), tmp_path)

        roundtripped = spd_to_symbol_lib(symbol_lib_to_spd(original), tmp_path)

        originals = {s[1]: s for s in extract_symbols_from_lib(original)}
        results = {s[1]: s for s in extract_symbols_from_lib(roundtripped)}
        assert set(originals) == set(results)

        # Every pin keeps its name, type, style, and alternates through the round
        # trip. The layout is re-derived on the way back, so geometry, unit and
        # part names, and properties are left out of the comparison.
        for name, symbol in originals.items():
            differences = compare_parts(
                symbol_to_part(symbol),
                symbol_to_part(results[name]),
                ignore=["names", "properties", "geometry"],
            )
            assert differences == [], f"{name}: {differences}"

    def test_symbol_lib_file_to_spd_file(self, tmp_path):
        """Test the file-level conversion and its overwrite check."""
        lib_file = tmp_path / "test.kicad_sym"
        rows = [
            ["testpart", ""],
            ["pin", "name", "type", "side", "style", "hidden"],
            ["1", "vcc", "power_in", "left", "line", "no"],
        ]
        lib = rows_to_symbol_lib(rows)
        add_quotes(lib)
        lib_file.write_text(str(lib))

        spd_file = symbol_lib_file_to_spd_file(str(lib_file))
        assert spd_file == str(tmp_path / "test.spd")
        assert "device testpart" in Path(spd_file).read_text()

        # A second conversion needs permission to overwrite the output.
        with pytest.raises(ValueError):
            symbol_lib_file_to_spd_file(str(lib_file))
        symbol_lib_file_to_spd_file(str(lib_file), overwrite=True)

    def test_symbol_lib_file_to_spd_file_rejects_non_kicad_sym(self, tmp_path):
        """Test that only .kicad_sym files are accepted."""
        csv_file = tmp_path / "test.csv"
        csv_file.write_text("testpart,\npin,name\n1,vcc\n")

        with pytest.raises(ValueError):
            symbol_lib_file_to_spd_file(str(csv_file))


# ============================================================================
# Tests for jpd (SPD <-> JPD conversion)
# ============================================================================

import json

from kipart.jpd import spd_to_jpd, jpd_to_spd, spd2jpd, jpd2spd


class TestPropertyNames:
    """Tests for what a property of a part can be called.

    KiCad names some of its own properties things like 'Manf#', so a name isn't
    held to the letters, digits, and underscores that make up a word: it's
    whatever sits before the colon of a property line.
    """

    def test_a_name_may_hold_any_character_but_whitespace_and_a_colon(self):
        from kipart.spd import is_property_name

        for name in ("Manf#", "manf#", "ki_fp_filters", "MPN-1", "Digi-Key#", "价格"):
            assert is_property_name(name), name

        for name in ("Manf Number", "a:b", "", " "):
            assert not is_property_name(name), name

    def test_a_property_named_with_a_hash_is_read(self):
        from kipart.spd import parse_spd, parse_spd_symbol

        part = parse_spd_symbol(
            parse_spd(
                "device pic32\n"
                "manf: Microchip Technology\n"
                "manf#: PIC32MM0064GPM028\n"
                "left\n"
                "i_  MCLR  1\n"
            )[0]
        )

        assert part["properties"] == {
            "manf": "Microchip Technology",
            "manf#": "PIC32MM0064GPM028",
        }

    def test_a_value_may_hold_colons_and_hashes_of_its_own(self):
        from kipart.spd import parse_spd, parse_spd_symbol

        # Only the first colon separates the name from the value.
        part = parse_spd_symbol(
            parse_spd(
                "device p\n"
                "Datasheet: https://example.com/ds.pdf?rev=D#page=3\n"
                "left\n"
                "i  a  1\n"
            )[0]
        )

        assert part["properties"]["Datasheet"] == (
            "https://example.com/ds.pdf?rev=D#page=3"
        )

    def test_a_pin_whose_name_holds_a_colon_is_still_a_pin(self):
        from kipart.spd import parse_spd, parse_spd_symbol

        # The colon of a property line follows its name directly, so this is a
        # pin line and not a property called 'b'.
        part = parse_spd_symbol(
            parse_spd("device p\nleft\nb  SDA:SCL  3\n")[0]
        )

        assert "properties" not in part
        assert part["units"][0]["left"][0]["name"] == "SDA:SCL"

    def test_a_property_named_with_a_hash_survives_a_trip_through_a_library(
        self, tmp_path
    ):
        from kipart.jpd import jpd_to_spd, spd_to_jpd
        from kipart.kilib2spd import symbol_lib_to_spd

        spd = (
            "device pic32\n"
            "manf#: PIC32MM0064GPM028\n"
            "left\n"
            "i_  MCLR  1\n"
            "right\n"
            "b   RA0   2\n"
        )

        lib = spd_to_symbol_lib(spd, tmp_path)
        assert "manf#: PIC32MM0064GPM028" in symbol_lib_to_spd(lib)

        # ...and through JPD, which used to refuse to write the name back out.
        assert spd_to_jpd(spd)["parts"][0]["properties"] == {
            "manf#": "PIC32MM0064GPM028"
        }
        assert "manf#: PIC32MM0064GPM028" in jpd_to_spd(spd_to_jpd(spd))

    def test_a_property_name_with_a_space_is_still_refused(self):
        from kipart.jpd import jpd_to_spd

        jpd = {
            "parts": [
                {
                    "name": "p",
                    "properties": {"Manf Number": "x"},
                    "units": [{"left": [{"name": "a", "numbers": ["1"]}]}],
                }
            ]
        }

        with pytest.raises(ValueError, match="can't be written in SPD"):
            jpd_to_spd(jpd)


class TestJpd:
    """Tests for conversion between the SPD and JPD formats."""

    def test_spd_to_jpd(self):
        """Test converting SPD text into a JPD description."""
        jpd = spd_to_jpd(
            "device testpart\n"
            "Footprint: SOIC-8\n"
            "left\n"
            "i>      clk     1\n"
            "right\n"
            "-o!     out     2\n"
        )

        assert jpd["format"] == "jpd"
        assert jpd["parts"][0]["name"] == "testpart"
        assert jpd["parts"][0]["properties"] == {"Footprint": "SOIC-8"}

        unit = jpd["parts"][0]["units"][0]
        assert "name" not in unit  # A part with no unit directive has one unit.
        assert unit["left"] == [
            {"name": "clk", "numbers": ["1"], "type": "input", "style": "clock"}
        ]
        assert unit["right"] == [
            {
                "name": "out",
                "numbers": ["2"],
                "type": "output",
                "style": "inverted",
                "hidden": True,
            }
        ]

    def test_spd_to_jpd_units(self):
        """Test that unit directives become separate JPD units."""
        jpd = spd_to_jpd(
            "device testpart\n"
            "unit A\n"
            "left\n"
            "i       a       1\n"
            "unit B\n"
            "left\n"
            "i       b       2\n"
        )

        units = jpd["parts"][0]["units"]
        assert [unit["name"] for unit in units] == ["A", "B"]
        assert units[0]["left"][0]["name"] == "a"
        assert units[1]["left"][0]["name"] == "b"

    def test_spd_to_jpd_increment(self):
        """Test that an incrementing bus is flagged rather than expanded."""
        jpd = spd_to_jpd("device testpart\nleft\ni       a0      1 2 3\n")
        pin = jpd["parts"][0]["units"][0]["left"][0]

        assert pin["name"] == "a0"
        assert pin["numbers"] == ["1", "2", "3"]
        assert pin["increment"] is True

    def test_spd_to_jpd_repeated_name(self):
        """Test that pins sharing one name aren't flagged as incrementing."""
        jpd = spd_to_jpd("device testpart\nleft\np       gnd     10 20 30\n")
        pin = jpd["parts"][0]["units"][0]["left"][0]

        assert pin["numbers"] == ["10", "20", "30"]
        assert "increment" not in pin

    def test_spd_to_jpd_alternates(self):
        """Test that a re-used pin number becomes an alternate."""
        jpd = spd_to_jpd(
            "device testpart\nleft\nio      GPIO1   10\no       TX      10\n"
        )
        pins = jpd["parts"][0]["units"][0]["left"]

        assert len(pins) == 1
        assert pins[0]["name"] == "GPIO1"
        assert pins[0]["alternates"] == [
            {"name": "TX", "type": "output", "style": "line"}
        ]

    def test_spd_to_jpd_spacers(self):
        """Test that a run of spacers collapses into a single JPD spacer."""
        jpd = spd_to_jpd("device testpart\nleft\ni  a  1\n*\n*\ni  b  2\n")
        pins = jpd["parts"][0]["units"][0]["left"]

        assert pins[1] == {"spacer": 2}

    def test_jpd_to_spd(self):
        """Test converting a JPD description into SPD text."""
        spd = jpd_to_spd(
            {
                "parts": [
                    {
                        "name": "testpart",
                        "properties": {"Footprint": "SOIC-8"},
                        "units": [
                            {
                                "left": [
                                    {
                                        "name": "clk",
                                        "numbers": ["1"],
                                        "type": "input",
                                        "style": "inverted_clock",
                                        "hidden": True,
                                    },
                                    {"spacer": 2},
                                ],
                                "right": [
                                    {"name": "gnd", "numbers": ["7", "8"],
                                     "type": "power_in"}
                                ],
                            }
                        ],
                    }
                ]
            }
        )
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert lines[0] == ["device", "testpart"]
        assert ["Footprint:", "SOIC-8"] in lines
        assert ["i!>-", "clk", "1"] in lines
        assert ["*2"] in lines  # Several spacers are written as a count.
        assert ["p", "gnd", "7", "8"] in lines

    def test_jpd_to_spd_increment(self):
        """Test that the increment flag decides how numbered names are written."""
        pin = {"name": "a0", "numbers": ["1", "2"], "type": "input"}

        # Incrementing names ride on a single line, which is how SPD spells a bus.
        spd = jpd_to_spd(
            {"parts": [{"name": "p", "units": [{"left": [dict(pin, increment=True)]}]}]}
        )
        lines = [line.split() for line in spd.splitlines() if line.strip()]
        assert ["i", "a0", "1", "2"] in lines

        # Without it, the pins need a line each, or SPD would increment them.
        spd = jpd_to_spd({"parts": [{"name": "p", "units": [{"left": [pin]}]}]})
        lines = [line.split() for line in spd.splitlines() if line.strip()]
        assert ["i", "a0", "1"] in lines
        assert ["i", "a0", "2"] in lines

    def test_jpd_to_spd_alternates(self):
        """Test that alternates re-use the pin number of their pin."""
        spd = jpd_to_spd(
            {
                "parts": [
                    {
                        "name": "p",
                        "units": [
                            {
                                "left": [
                                    {
                                        "name": "GPIO1",
                                        "numbers": ["10"],
                                        "type": "bidirectional",
                                        "alternates": [
                                            {"name": "TX", "type": "output"}
                                        ],
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }
        )
        lines = [line.split() for line in spd.splitlines() if line.strip()]

        assert ["b", "GPIO1", "10"] in lines
        assert ["o", "TX", "10"] in lines

    def test_jpd_to_spd_errors(self):
        """Test that a malformed JPD description is rejected."""
        def convert(pin):
            return jpd_to_spd(
                {"parts": [{"name": "p", "units": [{"left": [pin]}]}]}
            )

        with pytest.raises(ValueError, match="parts"):
            jpd_to_spd({})

        with pytest.raises(ValueError, match="numbers"):
            convert({"name": "a"})

        with pytest.raises(ValueError, match="unknown type"):
            convert({"name": "a", "numbers": ["1"], "type": "bogus"})

        with pytest.raises(ValueError, match="unknown style"):
            convert({"name": "a", "numbers": ["1"], "style": "bogus"})

        with pytest.raises(ValueError, match="doesn't end"):
            convert({"name": "vcc", "numbers": ["1", "2"], "increment": True})

    def test_roundtrip_spd_jpd_spd(self, tmp_path):
        """Test that an SPD file survives the trip out to JPD and back."""
        spd_file = os.path.join(
            os.path.dirname(__file__), "..", "examples", "grabbag.spd"
        )
        with open(spd_file) as f:
            original = f.read()

        jpd = spd_to_jpd(original)
        roundtripped = jpd_to_spd(jpd)

        # The SPD text is reformatted, so compare what the two describe.
        def csv_rows(spd):
            rows = []
            for symbol_lines in parse_spd_file_from_text(spd, tmp_path):
                rows.extend(convert_spd_symbol(symbol_lines))
            return rows

        assert csv_rows(roundtripped) == csv_rows(original)

        # And a second trip through JPD changes nothing.
        assert spd_to_jpd(roundtripped) == jpd

    def test_spd2jpd_and_jpd2spd_files(self, tmp_path):
        """Test the file-level conversions and their overwrite checks."""
        spd_file = tmp_path / "part.spd"
        spd_file.write_text("device testpart\nleft\ni       vcc     1\n")

        jpd_file = spd2jpd(str(spd_file))
        assert jpd_file == str(tmp_path / "part.jpd")

        jpd = json.loads(Path(jpd_file).read_text())
        assert jpd["parts"][0]["name"] == "testpart"

        # Converting back needs permission to overwrite the original SPD file.
        with pytest.raises(ValueError, match="already exists"):
            jpd2spd(jpd_file)

        spd_file = jpd2spd(jpd_file, overwrite=True)
        assert "device testpart" in Path(spd_file).read_text()

        with pytest.raises(FileNotFoundError):
            spd2jpd(str(tmp_path / "missing.spd"))


def parse_spd_file_from_text(spd, tmp_path):
    """Parse SPD text by way of a temporary file."""
    path = tmp_path / "tmp.spd"
    path.write_text(spd)
    return parse_spd_file(path)
