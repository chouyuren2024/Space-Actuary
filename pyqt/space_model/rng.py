"""可重現的偽隨機數產生器：mulberry32（和遊戲 js/operations.js 的 makeRng 完全相同）。

狀態只有一個 32 位元整數，每產生一個亂數是 O(1)。給同一個種子，Python 和 JavaScript 會產生
一模一樣的數列，所以兩邊的蒙地卡羅模擬結果可以逐位比對（見 pyqt/verify.py）。

JavaScript 的位元運算會把數字轉成 32 位元整數；Python 的整數沒有位數上限，
所以這裡用 & 0xFFFFFFFF 和有號轉換，模擬 JavaScript 的 >>>、^、|、Math.imul。
"""

MASK32 = 0xFFFFFFFF


def _u32(x):
    return x & MASK32


def _i32(x):
    x &= MASK32
    return x - 0x100000000 if x & 0x80000000 else x


def _imul(a, b):
    return _i32(_u32(a) * _u32(b))


def make_rng(seed):
    a = _u32(seed)

    def mulberry32():
        nonlocal a
        a = _u32(a + 0x6D2B79F5)
        t = a
        t = _imul(_i32(t ^ (_u32(t) >> 15)), _i32(t | 1))
        t = _i32(t ^ (t + _imul(_i32(t ^ (_u32(t) >> 7)), _i32(t | 61))))
        return _u32(t ^ (_u32(t) >> 14)) / 4294967296

    return mulberry32
