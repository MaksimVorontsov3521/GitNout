-- Video_memory_vhdl: the video memory of fig. 19.3, written in VHDL in the same form as the
-- corrected sheet Video_memory_fixed.bdf, so both simulations must agree sample by sample.
--
-- Blocks:
--   RING    shift register of 8 words (DFFX8), its output is Q;
--   BUSMUX  multiplexer in front of the ring: recirculation of Q or the input word DATA;
--   CMP     comparator of Q with the frame-sync code KKS, its output is Synchro;
--   CNT     counter of the frame words, its carry is Over (modulus = frame length = 8);
--   RS1/RS2 two NAND gates forming the RS trigger with active-low inputs, its output is Get.
--
-- Control logic:
--   set   : NOT(Query AND Synchro)    a transfer request while the frame-sync code is on Q;
--   clear : INIT OR Query             the counter is zeroed by the request itself, so it counts
--                                     exactly the words that the batch writes;
--   reset : NOT((Synchro AND Over) OR INIT)  the counter walked the whole frame and the new
--                                     frame-sync code is on Q -> the batch is done;
--   sel   : Get OR INIT               DATA while writing or loading, otherwise recirculation.
-- Note 1: the batch ends on "Synchro AND Over" instead of just "Over".  With a free-running
--   counter the carry alone fires in the middle of a transfer as well, and the trigger would be
--   cleared after four written words.  The frame-sync code on Q marks the frame boundary, so the
--   pair (Synchro, Over) fires exactly once, when all eight words have been written.
-- Note 2: no register output of the counter feeds back into Get except the carry, i.e. the control
--   has no combinational loop; that is what makes the simulation reproducible.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity Video_memory_vhdl is
    port (
        DATA    : in  std_logic_vector(7 downto 0);
        CLK     : in  std_logic;
        KKS     : in  std_logic_vector(7 downto 0);
        Query   : in  std_logic;
        INIT    : in  std_logic;
        Q       : out std_logic_vector(7 downto 0);
        GET     : out std_logic;
        Synchro : out std_logic;
        Over    : out std_logic
    );
end entity Video_memory_vhdl;

architecture structural of Video_memory_vhdl is
    type mem_array is array (0 to 7) of std_logic_vector(7 downto 0);
    signal mem      : mem_array;                    -- the 8 words of the frame
    signal q_int    : std_logic_vector(7 downto 0); -- output of the last trigger
    signal aeb      : std_logic;                    -- Q = KKS
    signal s_bar    : std_logic;                    -- active-low SET of the trigger
    signal r_bar    : std_logic;                    -- active-low RESET of the trigger
    signal n1, n2   : std_logic;                    -- the two cross-coupled NAND gates
    signal get_int  : std_logic;                    -- state of the trigger
    signal sel      : std_logic;                    -- MUX select: 1 = DATA, 0 = recirculation
    signal cnt      : unsigned(2 downto 0);         -- word counter
    signal over_int : std_logic;                    -- counter carry: the frame is complete
begin
    -- CMP ---------------------------------------------------------------------------------
    aeb <= '1' when q_int = KKS else '0';
    Synchro <= aeb;

    -- CNT ---------------------------------------------------------------------------------
    process (CLK, INIT, Query)
    begin
        if INIT = '1' or Query = '1' then
            cnt <= (others => '0');
        elsif rising_edge(CLK) then
            cnt <= cnt + 1;
        end if;
    end process;
    over_int <= '1' when cnt = "111" else '0';
    Over <= over_int;

    -- RS1/RS2: NAND trigger, the inputs are active low, exactly as on the sheet ------------
    s_bar <= not (Query and aeb);
    r_bar <= not ((aeb and over_int) or INIT);
    n1 <= not (s_bar and n2);
    n2 <= not (r_bar and n1);
    get_int <= n1;
    GET <= get_int;

    -- BUSMUX ------------------------------------------------------------------------------
    sel <= get_int or INIT;

    -- RING --------------------------------------------------------------------------------
    process (CLK)
    begin
        if rising_edge(CLK) then
            if sel = '1' then
                mem(0) <= DATA;
            else
                mem(0) <= mem(7);
            end if;
            for i in 1 to 7 loop
                mem(i) <= mem(i - 1);
            end loop;
        end if;
    end process;
    q_int <= mem(7);
    Q <= q_int;
end architecture structural;
