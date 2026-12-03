library ieee;
use ieee.std_logic_1164.all;

entity ram4beh is
  port ( clk : in  std_logic;
         we  : in  std_logic;
         a   : in  std_logic_vector(1 downto 0);  
         d   : in  std_logic;                     
         q   : out std_logic );                   
end entity ram4beh;

architecture behaviour of ram4beh is
  type cell_array is array (0 to 3) of std_logic;
  signal cell : cell_array := (others => '0');    
  signal sel_bit : std_logic;                      
begin

  
  process (clk)
  begin
    if rising_edge(clk) then
      if we = '1' then
        if    a = "00" then cell(0) <= d;
        elsif a = "01" then cell(1) <= d;
        elsif a = "10" then cell(2) <= d;
        elsif a = "11" then cell(3) <= d;
        end if;
      end if;
    end if;
  end process;

  
  
  sel_bit <= cell(0) when a = "00" else
             cell(1) when a = "01" else
             cell(2) when a = "10" else
             cell(3) when a = "11" else '0';

  q <= sel_bit when we = '0' else 'Z';

end architecture behaviour;
