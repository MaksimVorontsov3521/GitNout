library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

entity video_memory_vhdl is
    Port (
        CLK     : in  STD_LOGIC;
        Query   : in  STD_LOGIC;
        DATA    : in  STD_LOGIC_VECTOR (7 downto 0);
        KKS     : in  STD_LOGIC_VECTOR (7 downto 0);
        Q       : out STD_LOGIC_VECTOR (7 downto 0);
        GET     : out STD_LOGIC;
        Synchro : out STD_LOGIC
    );
end video_memory_vhdl;

architecture Behavioral of video_memory_vhdl is

    type shift_reg_type is array (0 to 7) of STD_LOGIC_VECTOR (7 downto 0);
    signal dff_chain : shift_reg_type := (others => (others => '0'));

    signal mux_out     : STD_LOGIC_VECTOR (7 downto 0);
    signal q_int       : STD_LOGIC_VECTOR (7 downto 0);
    signal synchro_int : STD_LOGIC;
    
    -- ??????? ?? 0 ?? 7
    signal cnt         : integer range 0 to 7 := 0;
    signal over        : STD_LOGIC := '0';

    -- ????????? ???? RS-?????????
    signal rs1_q       : STD_LOGIC := '0';
    signal rs2_q       : STD_LOGIC := '0';
    signal and_out     : STD_LOGIC;

begin

    -- 1. ????????????? (BUSMUX)
    mux_out <= DATA when (rs2_q = '1') else q_int;

    -- 2. ????????? ??????? ?? 8 ???? (DFFX8)
    process(CLK)
    begin
        if rising_edge(CLK) then
            dff_chain(0) <= mux_out;
            for i in 1 to 7 loop
                dff_chain(i) <= dff_chain(i - 1);
            end loop;
        end if;
    end process;

    q_int <= dff_chain(7);
    Q     <= q_int;

    -- 3. ?????????? (Compare)
    synchro_int <= '1' when (q_int = KKS) else '0';
    Synchro     <= synchro_int;

    -- 4. ??????? ? ?????????? ??????? sclr ? ????????? ???????? over (cout)
    process(CLK)
    begin
        if rising_edge(CLK) then
            if synchro_int = '1' then
                cnt  <= 0;
                over <= '0';
            elsif cnt = 7 then
                cnt  <= 0;
                over <= '1'; -- ???????? ??????? ???????? ?? 1 ???? ??? ????????????
            else
                cnt  <= cnt + 1;
                over <= '0';
            end if;
        end if;
    end process;

    -- ?????????? ??????? ? (&)
    and_out <= rs1_q and synchro_int;

    -- 5 ? 6. ??? RS-???????? (????????? ????????? ??? ????????????? Synchro ? over)
    process(CLK, Query, over, and_out)
    begin
        if Query = '1' then
            rs1_q <= '1';
        elsif over = '1' then
            rs1_q <= '0';
        end if;

        if and_out = '1' then
            rs2_q <= '1';
        elsif over = '1' then
            rs2_q <= '0';
        end if;
    end process;

    GET <= rs2_q;

end Behavioral;
