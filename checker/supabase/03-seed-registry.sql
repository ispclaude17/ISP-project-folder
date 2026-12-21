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
