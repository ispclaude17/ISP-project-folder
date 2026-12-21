-- Made-up registry records for the Sharma Traders demo set. Not real people, businesses or identifiers.
insert into registry_pan (key, record_id, name) values
  ('AAAFS1234K', 'pan-1', 'Sharma Traders'),
  ('ABCPS1234D', 'pan-2', 'Asha Sharma'),
  ('BCDPS2345E', 'pan-3', 'Ravi Sharma')
on conflict (key) do nothing;
insert into registry_gstin (key, record_id, name, address) values
  ('24AAAFS1234K1ZH', 'gst-1', 'SHARMA TRADERS', 'Shop 9, Ring Road, Surat, Gujarat 395002')
on conflict (key) do nothing;
insert into registry_registration (key, record_id, name) values
  ('GJ-SRT-2020-0457', 'reg-1', 'Sharma Traders')
on conflict (key) do nothing;

-- Made-up records for the JR Roadlines Pvt. Ltd. demo set (directors Jayesh Rajde and Dhiren Rajde). Not real.
-- Shamson Tradelink Pvt. Ltd. is deliberately NOT here: it is the high-risk demo set.
insert into registry_pan (key, record_id, name) values
  ('AABCJ4455R', 'pan-4', 'JR Roadlines Pvt. Ltd.'),
  ('BJRPR2211L', 'pan-5', 'Jayesh Rajde'),
  ('CDRPR3322M', 'pan-6', 'Dhiren Rajde')
on conflict (key) do nothing;
insert into registry_gstin (key, record_id, name, address) values
  ('24AABCJ4455R1Z4', 'gst-2', 'JR ROADLINES PVT. LTD.', 'Unit 12, Ashram Road, Ahmedabad, Gujarat 380009')
on conflict (key) do nothing;

-- Made-up records for the fifteen Workspace applications (checker/scripts/make_workspace_sets.py). Not real.
-- Rana Motors is deliberately NOT here: it is the application that is not in the registry.
insert into registry_pan (key, record_id, name) values
  ('AAAFP1137K', 'pan-w1', 'Patel Textiles'),
  ('ABCPP2011F', 'pan-w1-1', 'Kiran Patel'),
  ('ABCPP2012G', 'pan-w1-2', 'Meena Patel'),
  ('AAACD1174K', 'pan-w2', 'Desai Agro Foods Pvt. Ltd.'),
  ('ABCPD2021G', 'pan-w2-1', 'Nilesh Desai'),
  ('ABCPD2022H', 'pan-w2-2', 'Hetal Desai'),
  ('AAAFM1211K', 'pan-w3', 'Mehta Logistics'),
  ('ABCPM2031H', 'pan-w3-1', 'Rohit Mehta'),
  ('ABCPM2032J', 'pan-w3-2', 'Sneha Mehta'),
  ('AAACC1248K', 'pan-w4', 'Chauhan Foods Pvt. Ltd.'),
  ('ABCPC2041J', 'pan-w4-1', 'Ajay Chauhan'),
  ('ABCPC2042K', 'pan-w4-2', 'Pooja Chauhan'),
  ('AAAFJ1285K', 'pan-w5', 'Joshi Plastics'),
  ('ABCPJ2051K', 'pan-w5-1', 'Harsh Joshi'),
  ('ABCPJ2052L', 'pan-w5-2', 'Ketan Joshi'),
  ('AAACT1322K', 'pan-w6', 'Trivedi Steel Pvt. Ltd.'),
  ('ABCPT2061L', 'pan-w6-1', 'Mitesh Trivedi'),
  ('ABCPT2062M', 'pan-w6-2', 'Rina Trivedi'),
  ('AAAFB1359K', 'pan-w7', 'Bhatt Electricals'),
  ('ABCPB2071M', 'pan-w7-1', 'Jignesh Bhatt'),
  ('ABCPB2072N', 'pan-w7-2', 'Komal Bhatt'),
  ('AAAFP1396K', 'pan-w8', 'Pandya Ceramics'),
  ('ABCPP2081N', 'pan-w8-1', 'Dhruv Pandya'),
  ('ABCPP2082D', 'pan-w8-2', 'Isha Pandya'),
  ('AAAFV1433K', 'pan-w9', 'Vyas Industries'),
  ('ABCPV2091D', 'pan-w9-1', 'Sunil Vyas'),
  ('ABCPV2092E', 'pan-w9-2', 'Anita Vyas'),
  ('AAAFS1470K', 'pan-w10', 'Shah Bearings Industries'),
  ('ABCPS2101E', 'pan-w10-1', 'Paresh Shah'),
  ('ABCPS2102F', 'pan-w10-2', 'Dipti Shah'),
  ('AAAFM1507K', 'pan-w11', 'Modi Industries'),
  ('ABCPM2111F', 'pan-w11-1', 'Bhavin Modi'),
  ('ABCPM2112G', 'pan-w11-2', 'Nisha Modi'),
  ('AAACK1544K', 'pan-w12', 'Kothari Industries Pvt. Ltd.'),
  ('ABCPK2121G', 'pan-w12-1', 'Alok Kothari'),
  ('ABCPK2122H', 'pan-w12-2', 'Sheetal Kothari'),
  ('AAAFA1581K', 'pan-w13', 'Amin Printers'),
  ('ABCPA2131H', 'pan-w13-1', 'Jatin Amin'),
  ('ABCPA2132J', 'pan-w13-2', 'Rekha Amin'),
  ('AAAFS1655K', 'pan-w15', 'Solanki Traders'),
  ('ABCPS2151K', 'pan-w15-1', 'Manoj Solanki'),
  ('ABCPS2152L', 'pan-w15-2', 'Tina Solanki')
on conflict (key) do nothing;
insert into registry_gstin (key, record_id, name, address) values
  ('24AAAFP1137K1ZI', 'gst-w1', 'Patel Textiles', 'Shop 12, Relief Road, Ahmedabad, Gujarat 380015'),
  ('24AAACD1174K1ZV', 'gst-w2', 'Desai Agro Foods Pvt. Ltd.', 'Unit 4, Ashram Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFM1211K1ZU', 'gst-w3', 'Mehta Logistics', 'Office 9, SG Highway, Ahmedabad, Gujarat 380015'),
  ('24AAACC1248K1ZX', 'gst-w4', 'Chauhan Foods Pvt. Ltd.', 'Gala 3, CG Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFJ1285K1ZF', 'gst-w5', 'Joshi Plastics', 'Plot 21, Industrial Development Area, Ahmedabad, Gujarat 380015'),
  ('24AAACT1322K1ZP', 'gst-w6', 'Trivedi Steel Pvt. Ltd.', 'Plot 35, Industrial Development Area, Ahmedabad, Gujarat 380015'),
  ('24AAAFB1359K1ZO', 'gst-w7', 'Bhatt Electricals', 'Plot 8, Industrial Development Area, Ahmedabad, Gujarat 380015'),
  ('24AAAFP1396K1Z5', 'gst-w8', 'Pandya Ceramics', 'Plot 14, Industrial Development Area, Ahmedabad, Gujarat 380015'),
  ('24AAAFV1433K1ZD', 'gst-w9', 'Vyas Industries', 'Shop 5, Naroda Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFS1470K1ZB', 'gst-w10', 'Shah Bearings Industries', 'Shop 18, Kalupur Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFM1507K1ZN', 'gst-w11', 'Modi Industries', 'Shop 2, Maninagar Road, Ahmedabad, Gujarat 380015'),
  ('24AAACK1544K1ZQ', 'gst-w12', 'Kothari Industries Pvt. Ltd.', 'Office 6, Paldi Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFA1581K1ZP', 'gst-w13', 'Amin Printers', 'Shop 7, Gandhi Road, Ahmedabad, Gujarat 380015'),
  ('24AAAFS1655K1Z8', 'gst-w15', 'Solanki Traders', 'Shop 10, Law Garden Road, Ahmedabad, Gujarat 380015')
on conflict (key) do nothing;
insert into registry_registration (key, record_id, name) values
  ('GJ-AMD-2019-1007', 'reg-w1', 'Patel Textiles'),
  ('GJ-AMD-2019-1021', 'reg-w3', 'Mehta Logistics'),
  ('GJ-AMD-2019-1035', 'reg-w5', 'Joshi Plastics'),
  ('GJ-AMD-2019-1049', 'reg-w7', 'Bhatt Electricals'),
  ('GJ-AMD-2019-1056', 'reg-w8', 'Pandya Ceramics'),
  ('GJ-AMD-2019-1063', 'reg-w9', 'Vyas Industries'),
  ('GJ-AMD-2019-1070', 'reg-w10', 'Shah Bearings Industries'),
  ('GJ-AMD-2019-1077', 'reg-w11', 'Modi Industries'),
  ('GJ-AMD-2019-1091', 'reg-w13', 'Amin Printers'),
  ('GJ-AMD-2019-1105', 'reg-w15', 'Solanki Traders')
on conflict (key) do nothing;

-- Made-up records for the Patel Shah Associates LLP demo set (designated partners Tejas Patel and Reena Shah). Not real.
insert into registry_pan (key, record_id, name) values
  ('AAAFP6677Q', 'pan-llp-1', 'Patel Shah Associates LLP'),
  ('BTPPP3344R', 'pan-llp-2', 'Tejas Patel'),
  ('CRSPS5566S', 'pan-llp-3', 'Reena Shah')
on conflict (key) do nothing;
insert into registry_gstin (key, record_id, name, address) values
  ('24AAAFP6677Q1ZJ', 'gst-llp-1', 'PATEL SHAH ASSOCIATES LLP', 'Office 14, Law Garden Road, Ahmedabad, Gujarat 380006')
on conflict (key) do nothing;
