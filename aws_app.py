import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

import boto3
import click
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect
from botocore.exceptions import ClientError
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__)
secret_key = os.getenv("SECRET_KEY")
if not secret_key:
    raise RuntimeError("Set SECRET_KEY in the instance environment before starting MediStock.")

app.config.update(
    SECRET_KEY=secret_key,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
    DYNAMODB_TABLE=os.getenv("DYNAMODB_TABLE", "MediStock"),
    SNS_TOPIC_ARN=os.getenv("SNS_TOPIC_ARN", ""),
)

region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
endpoint_url = os.getenv("DYNAMODB_ENDPOINT_URL")
dynamodb = boto3.resource("dynamodb", region_name=region, endpoint_url=endpoint_url)
table = dynamodb.Table(app.config["DYNAMODB_TABLE"])
ddb_client = table.meta.client
sns = boto3.client("sns", region_name=region)
serializer = TypeSerializer()

csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"


class Admin(UserMixin):
    def __init__(self, username, password_hash):
        self.id = username
        self.username = username
        self.password_hash = password_hash

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


def utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0)


def entity_key(kind, entity_id):
    return {"PK": "{}#{}".format(kind, entity_id), "SK": "PROFILE"}


def list_entities(kind):
    records = []
    response = table.query(
        IndexName="GSI1",
        KeyConditionExpression=Key("GSI1PK").eq(kind),
    )
    records.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = table.query(
            IndexName="GSI1",
            KeyConditionExpression=Key("GSI1PK").eq(kind),
            ExclusiveStartKey=response["LastEvaluatedKey"],
        )
        records.extend(response.get("Items", []))
    return records


def get_entity(kind, entity_id):
    response = table.get_item(Key=entity_key(kind, entity_id), ConsistentRead=True)
    return response.get("Item")


def put_entity(item, create_only=False):
    params = {"Item": item}
    if create_only:
        params["ConditionExpression"] = "attribute_not_exists(PK)"
    table.put_item(**params)


def dynamo_value(value):
    return serializer.serialize(value)


def dynamo_map(value):
    return {key: dynamo_value(item) for key, item in value.items()}


def parse_int(value, label, minimum=0):
    try:
        number = int(value)
        if number < minimum:
            raise ValueError
        return number
    except (TypeError, ValueError):
        raise ValueError("{} must be at least {}.".format(label, minimum))


def parse_decimal(value, label):
    try:
        amount = Decimal(value or "0")
        if not amount.is_finite() or amount < 0:
            raise InvalidOperation
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError("{} must be a valid non-negative amount.".format(label))


def parse_date(value, label):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("{} must be a valid date.".format(label))


def record_time(record, key):
    return datetime.fromisoformat(record[key])


def build_catalogue():
    categories = {item["entity_id"]: item for item in list_entities("CATEGORY")}
    suppliers = {item["entity_id"]: item for item in list_entities("SUPPLIER")}
    medicines = []
    for item in list_entities("MEDICINE"):
        expiry = date.fromisoformat(item["expiry_date"]) if item.get("expiry_date") else None
        category = categories.get(item.get("category_id"), {})
        supplier = suppliers.get(item.get("supplier_id"))
        medicines.append(
            SimpleNamespace(
                id=item["entity_id"],
                name=item["name"],
                sku=item["sku"],
                batch_number=item.get("batch_number", ""),
                description=item.get("description"),
                category_id=item.get("category_id"),
                supplier_id=item.get("supplier_id"),
                quantity=int(item.get("quantity", 0)),
                reorder_level=int(item.get("reorder_level", 10)),
                expiry_date=expiry,
                cost_price=item.get("cost_price", Decimal("0.00")),
                selling_price=item.get("selling_price", Decimal("0.00")),
                category=SimpleNamespace(name=category.get("name", "Uncategorized")),
                supplier=SimpleNamespace(name=supplier["name"]) if supplier else None,
                is_low_stock=int(item.get("quantity", 0)) <= int(item.get("reorder_level", 10)),
                is_expired=expiry is not None and expiry < date.today(),
                _record=item,
            )
        )
    return medicines, categories, suppliers


def category_view(item, medicines=None):
    return SimpleNamespace(
        id=item["entity_id"],
        name=item["name"],
        description=item.get("description"),
        medicines=medicines or [],
    )


def supplier_view(item):
    return SimpleNamespace(
        id=item["entity_id"],
        name=item["name"],
        contact_person=item.get("contact_person"),
        phone=item.get("phone"),
        email=item.get("email"),
        address=item.get("address"),
    )


def medicine_by_id(medicine_id):
    record = get_entity("MEDICINE", medicine_id)
    if not record:
        return None
    category = get_entity("CATEGORY", record.get("category_id", ""))
    supplier = get_entity("SUPPLIER", record["supplier_id"]) if record.get("supplier_id") else None
    expiry = date.fromisoformat(record["expiry_date"]) if record.get("expiry_date") else None
    return SimpleNamespace(
        id=record["entity_id"],
        name=record["name"],
        sku=record["sku"],
        batch_number=record.get("batch_number", ""),
        description=record.get("description"),
        category_id=record.get("category_id"),
        supplier_id=record.get("supplier_id"),
        quantity=int(record.get("quantity", 0)),
        reorder_level=int(record.get("reorder_level", 10)),
        expiry_date=expiry,
        cost_price=record.get("cost_price", Decimal("0.00")),
        selling_price=record.get("selling_price", Decimal("0.00")),
        category=SimpleNamespace(name=category.get("name", "Uncategorized") if category else "Uncategorized"),
        supplier=SimpleNamespace(name=supplier["name"]) if supplier else None,
        is_low_stock=int(record.get("quantity", 0)) <= int(record.get("reorder_level", 10)),
        is_expired=expiry is not None and expiry < date.today(),
        _record=record,
    )


def transaction_view(item, kind):
    supplier = get_entity("SUPPLIER", item["supplier_id"]) if item.get("supplier_id") else None
    lines = []
    for line in item.get("items", []):
        medicine = SimpleNamespace(
            name=line["name"],
            sku=line["sku"],
            batch_number=line.get("batch_number", ""),
        )
        lines.append(
            SimpleNamespace(
                medicine=medicine,
                quantity=int(line["quantity"]),
                unit_price=line["unit_price"],
            )
        )
    if kind == "SALE":
        return SimpleNamespace(
            id=item["entity_id"],
            invoice_number=item["reference"],
            customer_name=item.get("customer_name"),
            sold_at=record_time(item, "created_at"),
            total=item["total"],
            items=lines,
        )
    return SimpleNamespace(
        id=item["entity_id"],
        reference=item["reference"],
        supplier=supplier,
        purchased_at=record_time(item, "created_at"),
        total=item["total"],
        items=lines,
    )


def low_stock_alert(medicine, new_quantity):
    topic_arn = app.config["SNS_TOPIC_ARN"]
    if not topic_arn:
        return "SNS_TOPIC_ARN is not configured; low-stock email was not sent."
    message = (
        "MediStock low-stock alert\n"
        "Medicine: {}\nSKU: {}\nAvailable: {}\nReorder threshold: {}".format(
            medicine["name"],
            medicine["sku"],
            new_quantity,
            medicine["reorder_level"],
        )
    )
    try:
        sns.publish(
            TopicArn=topic_arn,
            Subject="MediStock low-stock alert: {}".format(medicine["name"][:80]),
            Message=message,
        )
        return None
    except ClientError as error:
        app.logger.error("SNS low-stock notification failed: %s", error)
        return "Stock was saved, but SNS email notification failed: {}".format(error.response["Error"]["Code"])


def alert_if_threshold_crossed(medicine, old_quantity, new_quantity, old_threshold=None):
    threshold = int(medicine["reorder_level"])
    previous_threshold = threshold if old_threshold is None else int(old_threshold)
    was_low = old_quantity is not None and old_quantity <= previous_threshold
    if new_quantity <= threshold and not was_low:
        return low_stock_alert(medicine, new_quantity)
    return None


def transact_stock(kind, stock_changes, transaction):
    if len(stock_changes) > 99:
        raise ValueError("A transaction can include no more than 99 distinct medicines.")
    actions = []
    for medicine, quantity in stock_changes:
        key = entity_key("MEDICINE", medicine["entity_id"])
        if kind == "SALE":
            expression = (
                "SET #quantity = #quantity - :quantity"
            )
            condition = (
                "attribute_exists(PK) AND #quantity >= :quantity AND "
                "(attribute_not_exists(expiry_date) OR expiry_date >= :today)"
            )
            values = {":quantity": Decimal(quantity), ":today": date.today().isoformat()}
        else:
            expression = "SET #quantity = #quantity + :quantity, cost_price = :cost"
            condition = "attribute_exists(PK)"
            values = {":quantity": Decimal(quantity), ":cost": medicine["cost_price"]}
        actions.append(
            {
                "Update": {
                    "TableName": app.config["DYNAMODB_TABLE"],
                    "Key": dynamo_map(key),
                    "UpdateExpression": expression,
                    "ConditionExpression": condition,
                    "ExpressionAttributeNames": {"#quantity": "quantity"},
                    "ExpressionAttributeValues": dynamo_map(values),
                }
            }
        )
    actions.append(
        {
            "Put": {
                "TableName": app.config["DYNAMODB_TABLE"],
                "Item": dynamo_map(transaction),
                "ConditionExpression": "attribute_not_exists(PK)",
            }
        }
    )
    try:
        ddb_client.transact_write_items(TransactItems=actions)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code == "TransactionCanceledException":
            if kind == "SALE":
                raise ValueError("Stock changed, expired, or became insufficient. Refresh and retry.")
            raise ValueError("An inventory item changed during this purchase. Refresh and retry.")
        raise


@login_manager.user_loader
def load_user(username):
    record = get_entity("USER", username)
    return Admin(username, record["password_hash"]) if record else None


@app.context_processor
def inject_shared_context():
    def now():
        return datetime.now()

    if not current_user.is_authenticated:
        return {"now": now, "timedelta": timedelta}
    medicines = list_entities("MEDICINE")
    cutoff = (date.today() + timedelta(days=30)).isoformat()
    alert_count = sum(
        1
        for item in medicines
        if int(item.get("quantity", 0)) <= int(item.get("reorder_level", 10))
        or (item.get("expiry_date") and item["expiry_date"] <= cutoff)
    )
    return {"now": now, "timedelta": timedelta, "nav_alert_count": alert_count}


@app.route("/")
@login_required
def dashboard():
    medicines, _, _ = build_catalogue()
    today = date.today()
    alerts = [
        medicine
        for medicine in medicines
        if medicine.is_low_stock
        or (medicine.expiry_date and medicine.expiry_date <= today + timedelta(days=30))
    ]
    alerts.sort(key=lambda medicine: medicine.quantity)
    sales = [transaction_view(item, "SALE") for item in list_entities("SALE")]
    sales.sort(key=lambda sale: sale.sold_at, reverse=True)
    today_sales = sum(
        (sale.total for sale in sales if sale.sold_at.date() == today),
        Decimal("0.00"),
    )
    month_starts = []
    current_month = today.replace(day=1)
    for offset in range(5, -1, -1):
        month = current_month.month - offset
        year = current_month.year
        while month <= 0:
            month += 12
            year -= 1
        month_starts.append(date(year, month, 1))
    month_values = []
    for start in month_starts:
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_values.append(
            float(
                sum(
                    (sale.total for sale in sales if start <= sale.sold_at.date() < next_month),
                    Decimal("0.00"),
                )
            )
        )
    return render_template(
        "dashboard.html",
        counts={
            "medicine_count": len(medicines),
            "stock_count": sum(medicine.quantity for medicine in medicines),
            "low_stock_count": sum(medicine.is_low_stock for medicine in medicines),
            "expired_count": sum(medicine.is_expired for medicine in medicines),
            "expiring_count": sum(
                1
                for medicine in medicines
                if medicine.expiry_date and today <= medicine.expiry_date <= today + timedelta(days=30)
            ),
        },
        recent_sales=sales[:6],
        alerts=alerts[:8],
        month_labels=[month.strftime("%b %Y") for month in month_starts],
        month_values=month_values,
        today_sales=today_sales,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        record = get_entity("USER", username) if username else None
        if record and check_password_hash(record["password_hash"], request.form.get("password", "")):
            login_user(Admin(username, record["password_hash"]))
            return redirect(url_for("dashboard"))
        flash("Username or password is incorrect.", "danger")
    return render_template("login.html")


@app.post("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/medicines")
@login_required
def medicines():
    items, _, _ = build_catalogue()
    search = request.args.get("q", "").strip().casefold()
    status = request.args.get("status", "")
    cutoff = date.today() + timedelta(days=30)
    if search:
        items = [m for m in items if search in m.name.casefold() or search in m.sku.casefold()]
    if status == "alerts":
        items = [
            m for m in items
            if m.is_low_stock or (m.expiry_date and m.expiry_date <= cutoff)
        ]
    elif status == "low":
        items = [m for m in items if m.is_low_stock]
    elif status == "expired":
        items = [m for m in items if m.is_expired]
    elif status == "expiring":
        items = [m for m in items if m.expiry_date and date.today() <= m.expiry_date <= cutoff]
    items.sort(key=lambda medicine: medicine.name.casefold())
    return render_template(
        "medicines.html",
        medicines=items,
        categories=sorted(
            (category_view(item) for item in list_entities("CATEGORY")),
            key=lambda item: item.name,
        ),
        suppliers=sorted(
            (supplier_view(item) for item in list_entities("SUPPLIER")),
            key=lambda item: item.name,
        ),
        search=search,
        status=status,
    )


def medicine_form_values(form, medicine_id=None):
    name = form.get("name", "").strip()
    sku = form.get("sku", "").strip()
    category_id = form.get("category_id", "").strip()
    if not name or not sku:
        raise ValueError("Medicine name and SKU are required.")
    if not category_id or not get_entity("CATEGORY", category_id):
        raise ValueError("Select a valid category.")
    duplicate_sku = next(
        (
            item
            for item in list_entities("MEDICINE")
            if item["sku"].casefold() == sku.casefold() and item["entity_id"] != medicine_id
        ),
        None,
    )
    if duplicate_sku:
        raise ValueError("That SKU is already in use.")
    supplier_id = form.get("supplier_id", "").strip() or None
    if supplier_id and not get_entity("SUPPLIER", supplier_id):
        raise ValueError("Select a valid supplier.")
    return {
        "name": name,
        "sku": sku,
        "batch_number": form.get("batch_number", "").strip(),
        "description": form.get("description", "").strip(),
        "category_id": category_id,
        "supplier_id": supplier_id,
        "quantity": parse_int(form.get("quantity"), "Quantity"),
        "reorder_level": parse_int(form.get("reorder_level"), "Reorder level"),
        "expiry_date": parse_date(form.get("expiry_date"), "Expiry date"),
        "cost_price": parse_decimal(form.get("cost_price"), "Cost price"),
        "selling_price": parse_decimal(form.get("selling_price"), "Selling price"),
    }


@app.route("/medicines/new", methods=["GET", "POST"])
@app.route("/medicines/<medicine_id>/edit", methods=["GET", "POST"])
@login_required
def medicine_form(medicine_id=None):
    record = get_entity("MEDICINE", medicine_id) if medicine_id else None
    if medicine_id and not record:
        abort(404)
    medicine = medicine_by_id(medicine_id) if medicine_id else SimpleNamespace(
        id=None,
        name="",
        sku="",
        description="",
        category_id=None,
        supplier_id=None,
        quantity=0,
        reorder_level=10,
        expiry_date=None,
        cost_price=Decimal("0.00"),
        selling_price=Decimal("0.00"),
    )
    if request.method == "POST":
        try:
            values = medicine_form_values(request.form, medicine_id)
            saved_id = medicine_id or uuid.uuid4().hex
            item = {
                **entity_key("MEDICINE", saved_id),
                "entity_id": saved_id,
                "entity_type": "MEDICINE",
                "GSI1PK": "MEDICINE",
                "GSI1SK": values["name"].casefold(),
                **{key: value for key, value in values.items() if key != "expiry_date"},
                "updated_at": utcnow().isoformat(),
            }
            if values["expiry_date"]:
                item["expiry_date"] = values["expiry_date"].isoformat()
            if not medicine_id:
                item["created_at"] = item["updated_at"]
            put_entity(item, create_only=not medicine_id)
            notification_error = alert_if_threshold_crossed(
                item,
                record.get("quantity") if record else None,
                values["quantity"],
                record.get("reorder_level") if record else None,
            )
            flash(
                "Medicine {} successfully.".format("updated" if medicine_id else "added"),
                "success",
            )
            if notification_error:
                flash(notification_error, "warning")
            return redirect(url_for("medicines"))
        except ValueError as error:
            flash(str(error), "danger")
        except ClientError as error:
            app.logger.exception("Unable to save medicine")
            flash("Unable to save medicine: {}".format(error.response["Error"]["Code"]), "danger")
    return render_template(
        "medicine_form.html",
        medicine=medicine,
        categories=sorted(
            (category_view(item) for item in list_entities("CATEGORY")),
            key=lambda item: item.name,
        ),
        suppliers=sorted(
            (supplier_view(item) for item in list_entities("SUPPLIER")),
            key=lambda item: item.name,
        ),
    )


@app.post("/medicines/<medicine_id>/delete")
@login_required
def medicine_delete(medicine_id):
    item = get_entity("MEDICINE", medicine_id)
    if not item:
        abort(404)
    used = any(
        any(line.get("medicine_id") == medicine_id for line in transaction.get("items", []))
        for kind in ("SALE", "PURCHASE")
        for transaction in list_entities(kind)
    )
    if used:
        flash("This medicine has transaction history and cannot be deleted.", "warning")
    else:
        table.delete_item(
            Key=entity_key("MEDICINE", medicine_id),
            ConditionExpression="attribute_exists(PK)",
        )
        flash("Medicine deleted.", "success")
    return redirect(url_for("medicines"))


@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Category name is required.", "danger")
        elif any(item["name"].casefold() == name.casefold() for item in list_entities("CATEGORY")):
            flash("That category already exists.", "warning")
        else:
            category_id = uuid.uuid4().hex
            put_entity(
                {
                    **entity_key("CATEGORY", category_id),
                    "entity_id": category_id,
                    "entity_type": "CATEGORY",
                    "GSI1PK": "CATEGORY",
                    "GSI1SK": name.casefold(),
                    "name": name,
                    "description": request.form.get("description", "").strip(),
                },
                create_only=True,
            )
            flash("Category added.", "success")
            return redirect(url_for("categories"))
    categories_list = list_entities("CATEGORY")
    medicines_list = list_entities("MEDICINE")
    categories_with_medicines = [
        category_view(
            category,
            [
                medicine
                for medicine in medicines_list
                if medicine["category_id"] == category["entity_id"]
            ],
        )
        for category in categories_list
    ]
    return render_template(
        "categories.html",
        categories=sorted(categories_with_medicines, key=lambda item: item.name),
    )


@app.post("/categories/<category_id>/edit")
@login_required
def category_edit(category_id):
    category = get_entity("CATEGORY", category_id)
    if not category:
        abort(404)
    name = request.form.get("name", "").strip()
    if not name:
        flash("Category name is required.", "danger")
    elif any(
        item["entity_id"] != category_id and item["name"].casefold() == name.casefold()
        for item in list_entities("CATEGORY")
    ):
        flash("That category name is already in use.", "warning")
    else:
        category["name"] = name
        category["description"] = request.form.get("description", "").strip()
        category["GSI1SK"] = name.casefold()
        put_entity(category)
        flash("Category updated.", "success")
    return redirect(url_for("categories"))


@app.post("/categories/<category_id>/delete")
@login_required
def category_delete(category_id):
    category = get_entity("CATEGORY", category_id)
    if not category:
        abort(404)
    if any(item.get("category_id") == category_id for item in list_entities("MEDICINE")):
        flash("Move the category's medicines before deleting it.", "warning")
    else:
        table.delete_item(Key=entity_key("CATEGORY", category_id))
        flash("Category deleted.", "success")
    return redirect(url_for("categories"))


@app.route("/suppliers", methods=["GET", "POST"])
@login_required
def suppliers():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Supplier name is required.", "danger")
        else:
            supplier_id = uuid.uuid4().hex
            put_entity(
                {
                    **entity_key("SUPPLIER", supplier_id),
                    "entity_id": supplier_id,
                    "entity_type": "SUPPLIER",
                    "GSI1PK": "SUPPLIER",
                    "GSI1SK": name.casefold(),
                    "name": name,
                    "contact_person": request.form.get("contact_person", "").strip(),
                    "phone": request.form.get("phone", "").strip(),
                    "email": request.form.get("email", "").strip(),
                    "address": request.form.get("address", "").strip(),
                },
                create_only=True,
            )
            flash("Supplier added.", "success")
            return redirect(url_for("suppliers"))
    return render_template(
        "suppliers.html",
        suppliers=sorted(
            (supplier_view(item) for item in list_entities("SUPPLIER")),
            key=lambda item: item.name,
        ),
    )


@app.post("/suppliers/<supplier_id>/edit")
@login_required
def supplier_edit(supplier_id):
    supplier = get_entity("SUPPLIER", supplier_id)
    if not supplier:
        abort(404)
    name = request.form.get("name", "").strip()
    if not name:
        flash("Supplier name is required.", "danger")
    else:
        for field in ("name", "contact_person", "phone", "email", "address"):
            supplier[field] = request.form.get(field, "").strip()
        supplier["GSI1SK"] = name.casefold()
        put_entity(supplier)
        flash("Supplier updated.", "success")
    return redirect(url_for("suppliers"))


@app.post("/suppliers/<supplier_id>/delete")
@login_required
def supplier_delete(supplier_id):
    supplier = get_entity("SUPPLIER", supplier_id)
    if not supplier:
        abort(404)
    linked_medicine = any(item.get("supplier_id") == supplier_id for item in list_entities("MEDICINE"))
    linked_purchase = any(item.get("supplier_id") == supplier_id for item in list_entities("PURCHASE"))
    if linked_medicine or linked_purchase:
        flash("This supplier is linked to inventory or purchase history and cannot be deleted.", "warning")
    else:
        table.delete_item(Key=entity_key("SUPPLIER", supplier_id))
        flash("Supplier deleted.", "success")
    return redirect(url_for("suppliers"))


@app.route("/purchases")
@login_required
def purchases():
    rows = [transaction_view(item, "PURCHASE") for item in list_entities("PURCHASE")]
    rows.sort(key=lambda purchase: purchase.purchased_at, reverse=True)
    return render_template("purchases.html", purchases=rows[:100])


@app.route("/purchases/new", methods=["GET", "POST"])
@login_required
def purchase_new():
    if request.method == "POST":
        try:
            ids = request.form.getlist("medicine_id[]")
            quantities = request.form.getlist("quantity[]")
            prices = request.form.getlist("unit_price[]")
            if not ids or len(ids) != len(quantities) or len(ids) != len(prices):
                raise ValueError("Add at least one complete purchase item.")
            supplier_id = request.form.get("supplier_id") or None
            if supplier_id and not get_entity("SUPPLIER", supplier_id):
                raise ValueError("Select a valid supplier.")
            lines = []
            changes = {}
            total = Decimal("0.00")
            for medicine_id, quantity_value, price_value in zip(ids, quantities, prices):
                medicine = get_entity("MEDICINE", medicine_id)
                if not medicine:
                    raise ValueError("A selected medicine does not exist.")
                quantity = parse_int(quantity_value, "Quantity", 1)
                cost = parse_decimal(price_value, "Unit cost")
                lines.append(
                    {
                        "medicine_id": medicine_id,
                        "name": medicine["name"],
                        "sku": medicine["sku"],
                        "batch_number": medicine.get("batch_number", ""),
                        "quantity": quantity,
                        "unit_price": cost,
                    }
                )
                changes[medicine_id] = (medicine, changes.get(medicine_id, (None, 0))[1] + quantity)
                total += cost * quantity
            reference = "PO-{}-{}".format(utcnow().strftime("%Y%m%d%H%M%S"), uuid.uuid4().hex[:6].upper())
            purchase_id = uuid.uuid4().hex
            transaction = {
                **entity_key("PURCHASE", purchase_id),
                "entity_id": purchase_id,
                "entity_type": "PURCHASE",
                "GSI1PK": "PURCHASE",
                "GSI1SK": utcnow().isoformat(),
                "reference": reference,
                "supplier_id": supplier_id,
                "created_at": utcnow().isoformat(),
                "total": total,
                "items": lines,
            }
            stock_changes = []
            for medicine, quantity in changes.values():
                medicine["cost_price"] = next(
                    line["unit_price"] for line in reversed(lines) if line["medicine_id"] == medicine["entity_id"]
                )
                stock_changes.append((medicine, quantity))
            transact_stock("PURCHASE", stock_changes, transaction)
            flash("Purchase recorded; stock levels have been updated.", "success")
            return redirect(url_for("purchases"))
        except ValueError as error:
            flash(str(error), "danger")
        except ClientError as error:
            app.logger.exception("Unable to record purchase")
            flash("Unable to record purchase: {}".format(error.response["Error"]["Code"]), "danger")
    return render_template(
        "transaction_form.html",
        kind="purchase",
        medicines=sorted(build_catalogue()[0], key=lambda medicine: medicine.name.casefold()),
        suppliers=sorted(
            (supplier_view(item) for item in list_entities("SUPPLIER")),
            key=lambda item: item.name,
        ),
    )


@app.route("/sales")
@login_required
def sales():
    rows = [transaction_view(item, "SALE") for item in list_entities("SALE")]
    rows.sort(key=lambda sale: sale.sold_at, reverse=True)
    return render_template("sales.html", sales=rows[:100])


@app.route("/sales/new", methods=["GET", "POST"])
@login_required
def sale_new():
    if request.method == "POST":
        try:
            ids = request.form.getlist("medicine_id[]")
            quantities = request.form.getlist("quantity[]")
            if not ids or len(ids) != len(quantities):
                raise ValueError("Add at least one complete sale item.")
            lines = []
            changes = {}
            total = Decimal("0.00")
            initial_quantities = {}
            for medicine_id, quantity_value in zip(ids, quantities):
                medicine = get_entity("MEDICINE", medicine_id)
                if not medicine:
                    raise ValueError("A selected medicine does not exist.")
                quantity = parse_int(quantity_value, "Quantity", 1)
                expiry = date.fromisoformat(medicine["expiry_date"]) if medicine.get("expiry_date") else None
                if expiry and expiry < date.today():
                    raise ValueError("{} is expired and cannot be sold.".format(medicine["name"]))
                changes[medicine_id] = (medicine, changes.get(medicine_id, (None, 0))[1] + quantity)
                initial_quantities[medicine_id] = int(medicine["quantity"])
                price = medicine["selling_price"]
                lines.append(
                    {
                        "medicine_id": medicine_id,
                        "name": medicine["name"],
                        "sku": medicine["sku"],
                        "batch_number": medicine.get("batch_number", ""),
                        "quantity": quantity,
                        "unit_price": price,
                    }
                )
                total += price * quantity
            for medicine, quantity in changes.values():
                if int(medicine["quantity"]) < quantity:
                    raise ValueError(
                        "Insufficient stock for {} ({} available).".format(
                            medicine["name"], medicine["quantity"]
                        )
                    )
            sale_id = uuid.uuid4().hex
            invoice_number = "INV-{}-{}".format(utcnow().strftime("%Y%m%d%H%M%S"), sale_id[:6].upper())
            sale = {
                **entity_key("SALE", sale_id),
                "entity_id": sale_id,
                "entity_type": "SALE",
                "GSI1PK": "SALE",
                "GSI1SK": utcnow().isoformat(),
                "reference": invoice_number,
                "customer_name": request.form.get("customer_name", "").strip() or None,
                "created_at": utcnow().isoformat(),
                "total": total,
                "items": lines,
            }
            transact_stock("SALE", list(changes.values()), sale)
            for medicine, quantity in changes.values():
                new_quantity = initial_quantities[medicine["entity_id"]] - quantity
                notification_error = alert_if_threshold_crossed(
                    medicine,
                    initial_quantities[medicine["entity_id"]],
                    new_quantity,
                )
                if notification_error:
                    flash(notification_error, "warning")
            flash("Sale completed and stock levels updated.", "success")
            return redirect(url_for("invoice", sale_id=sale_id))
        except ValueError as error:
            flash(str(error), "danger")
        except ClientError as error:
            app.logger.exception("Unable to complete sale")
            flash("Unable to complete sale: {}".format(error.response["Error"]["Code"]), "danger")
    return render_template(
        "transaction_form.html",
        kind="sale",
        medicines=sorted(build_catalogue()[0], key=lambda medicine: medicine.name.casefold()),
    )


@app.route("/sales/<sale_id>/invoice")
@login_required
def invoice(sale_id):
    record = get_entity("SALE", sale_id)
    if not record:
        abort(404)
    return render_template("invoice.html", sale=transaction_view(record, "SALE"))


@app.route("/reports")
@login_required
def reports():
    period = request.args.get("period", "daily")
    today = date.today()
    if period == "monthly":
        start = today.replace(day=1)
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        period = "daily"
        start = today
        end = today + timedelta(days=1)
    sales_rows = [
        transaction_view(item, "SALE")
        for item in list_entities("SALE")
        if start <= record_time(item, "created_at").date() < end
    ]
    purchase_rows = [
        transaction_view(item, "PURCHASE")
        for item in list_entities("PURCHASE")
        if start <= record_time(item, "created_at").date() < end
    ]
    sales_rows.sort(key=lambda sale: sale.sold_at, reverse=True)
    purchase_rows.sort(key=lambda purchase: purchase.purchased_at, reverse=True)
    return render_template(
        "reports.html",
        period=period,
        start=start,
        sales=sales_rows,
        purchases=purchase_rows,
        sales_total=sum((sale.total for sale in sales_rows), Decimal("0.00")),
        purchases_total=sum((purchase.total for purchase in purchase_rows), Decimal("0.00")),
    )


@app.cli.command("init-admin")
def init_admin():
    """Create the first administrator directly in DynamoDB."""
    username = os.getenv("ADMIN_USERNAME", "admin").strip()
    if get_entity("USER", username):
        click.echo("Admin account already exists.")
        return
    password = os.getenv("ADMIN_PASSWORD", "")
    if not password:
        password = click.prompt("Create an admin password", hide_input=True, confirmation_prompt=True)
    if len(password) < 12:
        raise click.ClickException("Admin password must be at least 12 characters.")
    timestamp = utcnow().isoformat()
    put_entity(
        {
            **entity_key("USER", username),
            "entity_id": username,
            "entity_type": "USER",
            "GSI1PK": "USER",
            "GSI1SK": username.casefold(),
            "username": username,
            "password_hash": generate_password_hash(password),
            "created_at": timestamp,
        },
        create_only=True,
    )
    click.echo("Admin account created in DynamoDB. Username: {}".format(username))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
