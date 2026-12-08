library ieee;
use ieee.std_logic_1164.all;

entity 2_ram4_VHDL is
  port ( A0 : in  std_logic;
         A1 : in  std_logic;
         D  : in  std_logic;
         C  : in  std_logic;
         Q  : out std_logic );
end entity 2_ram4_VHDL;

architecture behaviour of 2_ram4_VHDL is
  type cell_array is array (0 to 3) of std_logic;
  signal cell : cell_array := (others => '0');
  signal addr : std_logic_vector(1 downto 0);
begin

  addr <= A1 & A0;

  process (C)
  begin
    if rising_edge(C) then
      if    addr = "00" then cell(0) <= D;
      elsif addr = "01" then cell(1) <= D;
      elsif addr = "10" then cell(2) <= D;
      elsif addr = "11" then cell(3) <= D;
      end if;
    end if;
  end process;

  Q <= cell(0) when addr = "00" else
       cell(1) when addr = "01" else
       cell(2) when addr = "10" else
       cell(3) when addr = "11" else 'Z';

end architecture behaviour;
