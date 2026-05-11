from app.routers.expense_imports import (
    _csv_dict_rows,
    _extract_amount,
    _first_value,
    _guess_currency,
    _looks_like_income,
    _ofx_dict_rows,
    _parse_date,
    _parse_amount,
    _parse_rows,
    AMOUNT_HEADERS,
    DATE_HEADERS,
    DESCRIPTION_HEADERS,
)


def test_wechat_csv_with_preamble_parses_expense_row():
    content = "\n".join([
        "微信支付账单明细", "导出时间：2026-05-10", "",
        "交易时间,交易类型,交易对方,商品,收/支,金额(元),支付方式,当前状态,交易单号,商户单号,备注",
        "2026-05-09 12:30:00,商户消费,星巴克,拿铁,支出,¥5.60,零钱,支付成功,wx-1,m-1,Leo 咖啡",
    ]).encode("utf-8")
    rows = _csv_dict_rows(content)
    row = rows[0]
    assert _parse_date(_first_value(row, DATE_HEADERS)).isoformat() == "2026-05-09"
    assert _extract_amount(row) == 5.6
    assert not _looks_like_income(row)
    assert "星巴克" in (_first_value(row, DESCRIPTION_HEADERS) or "")


def test_alipay_csv_with_chinese_parentheses_parses_and_skips_income():
    expense = "交易创建时间,交易分类,交易对方,商品说明,金额（元）,收/支,交易状态,交易订单号\n2026/05/08 09:01:02,餐饮美食,喜茶,多肉葡萄,28.00,支出,交易成功,ali-1\n"
    rows = _csv_dict_rows(expense.encode("gb18030"))
    assert _parse_date(_first_value(rows[0], DATE_HEADERS)).isoformat() == "2026-05-08"
    assert _extract_amount(rows[0]) == 28.0
    assert not _looks_like_income(rows[0])

    income = "交易创建时间,交易分类,交易对方,商品说明,金额（元）,收/支,交易状态,交易订单号\n2026/05/08 10:01:02,退款,商家,退款,28.00,收入,交易成功,ali-2\n"
    row = _csv_dict_rows(income.encode("utf-8"))[0]
    assert _looks_like_income(row)


def test_bank_csv_negative_amount_and_usd_header():
    row = {
        "Transaction Date": "05/07/2026",
        "Post Date": "05/08/2026",
        "Description": "UBER TRIP",
        "Category": "Travel",
        "Type": "Sale",
        "Amount (USD)": "-16.42",
    }
    assert _parse_date(_first_value(row, DATE_HEADERS)).isoformat() == "2026-05-07"
    assert _extract_amount(row) == 16.42
    assert _guess_currency(row, "chase") == "USD"
    assert not _looks_like_income(row)


def test_ofx_rows_are_supported():
    content = b"""
    <OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
    <STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260507120000<FITID>bank-1<TRNAMT>-12.34<NAME>MTA<MEMO>Subway
    </BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
    """
    rows = _ofx_dict_rows(content)
    assert rows[0]["fitid"] == "bank-1"
    assert _parse_date(rows[0]["dtposted"]).isoformat() == "2026-05-07"
    assert _parse_amount(rows[0]["trnamt"]) == 12.34


def test_parse_rows_rejects_unknown_extension():
    try:
        _parse_rows(b"x", "bill.txt")
    except Exception as exc:
        assert "CSV" in str(exc)
    else:
        raise AssertionError("unknown extension should fail")
