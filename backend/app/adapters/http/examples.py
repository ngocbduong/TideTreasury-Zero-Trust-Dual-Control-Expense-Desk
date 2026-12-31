"""Small ERP extracts that /docs offers as example input."""

SAMPLE_SOD_CSV = (
    "user_id,full_name,department,tcode\n"
    "USR_CARTER,David Carter,Accounts Payable,XK01\n"
    "USR_CARTER,David Carter,Accounts Payable,F110\n"
    "USR_BENNETT,Claire Bennett,Procurement,ME21N\n"
    "USR_BENNETT,Claire Bennett,Procurement,MIRO\n"
    "USR_CLEAN,Hannah Lin,Treasury,FB03"
)

SAMPLE_JET_CSV = (
    "doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description,iban\n"
    "BKPF-0001,2026-11-14T22:30:00,USR_CARTER,VEND-9001,50000.00,EUR,MANUAL,urgent override year-end,NL91ABNA0417164300\n"
    "BKPF-0002,2026-11-16T09:15:00,USR_BENNETT,VEND-SPLIT,3100.00,EUR,MANUAL,Consulting part 1,\n"
    "BKPF-0003,2026-11-16T14:40:00,USR_BENNETT,VEND-SPLIT,2450.00,EUR,MANUAL,Consulting part 2,\n"
    "BKPF-0005,2026-11-17T10:00:00,USR_CLEAN,VEND-1004,8123.45,EUR,AUTO,Regular cloud invoice,DE89370400440532013000"
)

SAMPLE_TB_CSV = (
    "account_code,account_name,category,audit_cycle,py_closing,cy_opening,cy_debit,cy_credit,cy_closing\n"
    "1000,Cash and Bank,ASSET,Cash & Bank,420000,420000,1950000,1890000,480000\n"
    "1200,Accounts Receivable,ASSET,Revenue & AR,380000,380000,2600000,2350000,630000\n"
    "1400,Merchandise Inventory,ASSET,Inventory,290000,290000,1500000,1360000,430000\n"
    "2000,Accounts Payable,LIABILITY,Purchases & AP,310000,310000,1400000,1440000,350000\n"
    "4000,Product Revenue,REVENUE,Revenue & AR,2100000,0,50000,2675000,2625000\n"
    "5000,Cost of Goods Sold,COGS,Inventory,1260000,0,1410000,15000,1395000\n"
    "6100,Payroll & Admin OpEx,OPEX,Payroll & OpEx,520000,0,610000,10000,600000"
)

SAMPLE_CYCLE_CSV = (
    "doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity\n"
    "REV-9001,2026-12-30,4000,Product Revenue,Revenue & AR,95000,MANUAL,Nordic Retail Ltd,Year-end enterprise license shipment,,2027-01-03,,,,,,,,\n"
    "AR-1002,2026-06-15,1200,Accounts Receivable,Revenue & AR,48000,AUTO,Alpine Logistics SA,Overdue Q2 invoice,2026-07-15,,,,,,,,,\n"
    "AP-3001,2026-11-20,2000,Accounts Payable,Purchases & AP,62000,AUTO,CloudCore Vendor,Server cluster billing,,,PO-881,GRN-881,50000,50000,,,,\n"
    "AP-3002,2027-01-06,2000,Accounts Payable,Purchases & AP,38000,AUTO,EuroLegal Advisory,Q4 legal audit accrual,,2026-12-20,PO-890,GRN-890,38000,38000,,,,\n"
    "CSH-4001,2026-12-30,1000,Cash and Bank,Cash & Bank,120000,AUTO,Treasury Interbank,Year-end interbank transfer,,,,,,,,,,,\n"
    "INV-5001,2026-12-31,1400,Merchandise Inventory,Inventory,80000,AUTO,Warehouse EU-1,Legacy hardware stock,,,,,,,,160,110,500\n"
    "FA-6001,2026-10-12,1600,Property Plant & Equipment,Fixed Assets,24500,MANUAL,Facility Services,Routine HVAC repair and maintenance,,,,,,,,,,,\n"
    "PAY-7001,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,6200,PAYROLL,Liam Connor,December salary,,,,,,,EU89370400440532013000,,,\n"
    "PAY-7002,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,5900,PAYROLL,Ghost Contractor,December salary,,,,,,,EU89370400440532013000,,,\n"
    "GL-8001,2027-01-04,3000,Suspense & Closing,GL Closing,110000,CLOSING,CFO Office,Top-side consolidation override adjustment,,,,,,,,,,,"
)
