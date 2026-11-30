use std::collections::HashMap;

pub struct EthiopianDate {
    pub year: i32,
    pub month: usize, // 1..=13
    pub day: i32,
    pub dow: usize, // 0=Sun .. 6=Sat
    pub month_name: &'static str,
}

pub struct EthioEngine;

impl EthioEngine {
    pub const EPOCH_JDN: i32 = 1_724_221;

    pub const MONTH_AM: [&'static str; 13] = [
        "መስከረም", "ጥቅምት", "ኅዳር", "ታኅሣሥ", "ጥር", "የካቲት", "መጋቢት", "ሚያዝያ", "ግንቦት", "ሰኔ",
        "ሐምሌ", "ነሐሴ", "ጳጉሜ",
    ];
    pub const DOW_AM: [&'static str; 7] = ["እሑድ", "ሰኞ", "ማክሰኞ", "ረቡዕ", "ሐሙስ", "ዓርብ", "ቅዳሜ"];

    pub fn g2jdn(y: i32, m: i32, d: i32) -> i32 {
        let a = (14 - m) / 12;
        let yy = y + 4800 - a;
        let mm = m + 12 * a - 3;
        d + (153 * mm + 2) / 5 + 365 * yy + yy / 4 - yy / 100 + yy / 400 - 32045
    }

    fn jdn_to_eth(jdn: i32) -> (i32, usize, i32) {
        let r = jdn - Self::EPOCH_JDN;
        let cyc = r / 1461;
        let rem = r % 1461;
        let yi = if rem >= 1096 { 3 } else if rem >= 730 { 2 } else if rem >= 365 { 1 } else { 0 };
        let doy = rem - [0, 365, 730, 1096][yi];
        let ey = cyc * 4 + yi as i32 + 1;
        let mut em = doy / 30 + 1;
        let mut ed = doy % 30 + 1;
        if em > 13 {
            em = 13;
            ed = doy - 360 + 1;
        }
        (ey, em as usize, ed)
    }

    /// Leap years are ey % 4 == 3, so leap days before year `ey` = ey / 4
    /// (consistent with from_gregorian).
    fn eth_to_jdn(ey: i32, em: usize, ed: i32) -> i32 {
        Self::EPOCH_JDN + (ey - 1) * 365 + ey / 4 + ((em as i32) - 1) * 30 + (ed - 1)
    }

    pub fn from_gregorian(gy: i32, gm: i32, gd: i32) -> EthiopianDate {
        let jdn = Self::g2jdn(gy, gm, gd);
        let (ey, em, ed) = Self::jdn_to_eth(jdn);
        EthiopianDate {
            year: ey,
            month: em,
            day: ed,
            dow: ((jdn + 1) % 7) as usize,
            month_name: Self::MONTH_AM[em - 1],
        }
    }

    pub fn days_in_month(ey: i32, em: usize) -> i32 {
        if em == 13 {
            if (ey + 1) % 4 == 0 { 6 } else { 5 }
        } else {
            30
        }
    }

    pub fn month_start_dow(ey: i32, em: usize) -> usize {
        ((Self::eth_to_jdn(ey, em, 1) + 1) % 7) as usize
    }

    pub fn get_holidays_for_year(ey: i32) -> HashMap<(usize, i32), &'static str> {
        let mut h = HashMap::new();
        h.insert((1, 1), "ዕንቁጣጣሽ");
        h.insert((1, 17), "መስቀል");
        h.insert((5, 11), "ጥምቀት");
        h.insert((6, 23), "አድዋ");
        h.insert((4, if (ey + 1) % 4 == 0 { 28 } else { 29 }), "ገና");

        let tinsae: HashMap<i32, (usize, i32)> = [
            (2016, (8, 8)), (2017, (8, 16)), (2018, (8, 4)), (2019, (8, 24)), (2020, (8, 12)),
            (2021, (8, 1)), (2022, (8, 21)), (2023, (8, 10)), (2024, (8, 29)), (2025, (8, 18)),
            (2026, (8, 7)), (2027, (8, 27)), (2028, (8, 15)), (2029, (8, 4)), (2030, (8, 24)),
        ]
        .into_iter()
        .collect();
        let &(tm, td) = tinsae.get(&ey).unwrap_or(&(8, 20));
        h.insert((tm, td), "ትንሳኤ");

        let (_, sm, sd) = Self::jdn_to_eth(Self::eth_to_jdn(ey, tm, td) - 2);
        h.insert((sm, sd), "ስቅለት");
        h
    }
}
