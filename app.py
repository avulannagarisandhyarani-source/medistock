import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import click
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
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import func, inspect, or_, text
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

secret_key = os.getenv("SECRET_KEY")
if not secret_key:
    raise RuntimeError("Set SECRET_KEY in your .env file before starting MediStock.")

app = Flask(__name__, instance_relative_config=True)
os.makedirs(app.instance_path, exist_ok=True)
app.config.update(
    SECRET_KEY=secret_key,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true",
    SQLALCHEMY_DATABASE_URI=os.getenv(
        "DATABASE_URL", "sqlite:///" + os.path.join(app.instance_path, "medistock.db")
    ).replace("mysql://", "mysql+pymysql://", 1),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
)

db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255))
    medicines = db.relationship("Medicine", back_populates="category")


class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    contact_person = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    address = db.Column(db.String(255))
    medicines = db.relationship("Medicine", back_populates="supplier")


class Medicine(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, index=True)
    sku = db.Column(db.String(60), unique=True, nullable=False, index=True)
    batch_number = db.Column(db.String(80), nullable=False, default="")
    description = db.Column(db.String(255))
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=True)
    quantity = db.Column(db.Integer, nullable=False, default=0)
    reorder_level = db.Column(db.Integer, nullable=False, default=10)
    expiry_date = db.Column(db.Date, nullable=True)
    cost_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    selling_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    category = db.relationship("Category", back_populates="medicines")
    supplier = db.relationship("Supplier", back_populates="medicines")

    @property
    def is_low_stock(self):
        return self.quantity <= self.reorder_level

    @property
    def is_expired(self):
        return self.expiry_date is not None and self.expiry_date < date.today()


class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=True)
    purchased_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    reference = db.Column(db.String(60), unique=True, nullable=False)
    total = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    supplier = db.relationship("Supplier")
    items = db.relationship("PurchaseItem", cascade="all, delete-orphan")


class PurchaseItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchase.id"), nullable=False)
    medicine_id = db.Column(db.Integer, db.ForeignKey("medicine.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_cost = db.Column(db.Numeric(10, 2), nullable=False)
    medicine = db.relationship("Medicine")


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sold_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    invoice_number = db.Column(db.String(60), unique=True, nullable=False)
    customer_name = db.Column(db.String(120))
    total = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    items = db.relationship("SaleItem", cascade="all, delete-orphan")


class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sale.id"), nullable=False)
    medicine_id = db.Column(db.Integer, db.ForeignKey("medicine.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    medicine = db.relationship("Medicine")


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def parse_decimal(value, label):
    try:
        amount = Decimal(value or "0")
        if not amount.is_finite() or amount < 0:
            raise InvalidOperation
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError("{} must be a valid non-negative amount.".format(label))


def parse_int(value, label, minimum=0):
    try:
        number = int(value)
        if number < minimum:
            raise ValueError
        return number
    except (TypeError, ValueError):
        raise ValueError("{} must be at least {}.".format(label, minimum))


def form_date(value, label):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("{} must be a valid date.".format(label))


def form_error(error):
    db.session.rollback()
    flash(str(error), "danger")


def dashboard_counts():
    medicines = Medicine.query.all()
    return {
        "medicine_count": len(medicines),
        "stock_count": sum(m.quantity for m in medicines),
        "low_stock_count": sum(m.is_low_stock for m in medicines),
        "expired_count": sum(m.is_expired for m in medicines),
        "expiring_count": sum(
            1
            for m in medicines
            if m.expiry_date and date.today() <= m.expiry_date <= date.today() + timedelta(days=30)
        ),
    }


@app.context_processor
def inject_alert_count():
    from datetime import timedelta

    def now():
        return datetime.now()

    if not current_user.is_authenticated:
        return {"now": now, "timedelta": timedelta}
    return {
        "now": now,
        "timedelta": timedelta,
        "nav_alert_count": Medicine.query.filter(
            or_(
                Medicine.quantity <= Medicine.reorder_level,
                Medicine.expiry_date <= date.today() + timedelta(days=30),
            )
        ).count()
    }


@app.route("/")
@login_required
def dashboard():
    counts = dashboard_counts()
    recent_sales = Sale.query.order_by(Sale.sold_at.desc()).limit(6).all()
    alerts = Medicine.query.filter(
        or_(
            Medicine.quantity <= Medicine.reorder_level,
            Medicine.expiry_date <= date.today() + timedelta(days=30),
        )
    ).order_by(Medicine.quantity.asc()).limit(8).all()
    month_starts = []
    current_month = date.today().replace(day=1)
    for offset in range(5, -1, -1):
        month = current_month.month - offset
        year = current_month.year
        while month <= 0:
            month += 12
            year -= 1
        month_starts.append(date(year, month, 1))
    month_labels = [month.strftime("%b %Y") for month in month_starts]
    month_values = []
    for start in month_starts:
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        amount = db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.sold_at >= start, Sale.sold_at < end
        ).scalar()
        month_values.append(float(amount))
    return render_template(
        "dashboard.html",
        counts=counts,
        recent_sales=recent_sales,
        alerts=alerts,
        month_labels=month_labels,
        month_values=month_values,
        today_sales=db.session.query(func.coalesce(func.sum(Sale.total), 0)).filter(
            Sale.sold_at >= datetime.combine(date.today(), datetime.min.time())
        ).scalar(),
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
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
    query = Medicine.query
    search = request.args.get("q", "").strip()
    if search:
        query = query.filter(
            or_(Medicine.name.ilike("%{}%".format(search)), Medicine.sku.ilike("%{}%".format(search)))
        )
    status = request.args.get("status", "")
    if status == "alerts":
        query = query.filter(
            or_(
                Medicine.quantity <= Medicine.reorder_level,
                Medicine.expiry_date <= date.today() + timedelta(days=30),
            )
        )
    elif status == "low":
        query = query.filter(Medicine.quantity <= Medicine.reorder_level)
    elif status == "expired":
        query = query.filter(Medicine.expiry_date < date.today())
    elif status == "expiring":
        query = query.filter(
            Medicine.expiry_date >= date.today(),
            Medicine.expiry_date <= date.today() + timedelta(days=30),
        )
    return render_template(
        "medicines.html",
        medicines=query.order_by(Medicine.name).all(),
        categories=Category.query.order_by(Category.name).all(),
        suppliers=Supplier.query.order_by(Supplier.name).all(),
        search=search,
        status=status,
    )


@app.route("/medicines/new", methods=["GET", "POST"])
@app.route("/medicines/<int:medicine_id>/edit", methods=["GET", "POST"])
@login_required
def medicine_form(medicine_id=None):
    medicine = db.session.get(Medicine, medicine_id) if medicine_id else Medicine()
    if medicine_id and not medicine:
        abort(404)
    if request.method == "POST":
        try:
            name = request.form.get("name", "").strip()
            sku = request.form.get("sku", "").strip()
            if not name or not sku:
                raise ValueError("Medicine name and SKU are required.")
            existing = Medicine.query.filter_by(sku=sku).first()
            if existing and existing.id != medicine.id:
                raise ValueError("That SKU is already in use.")
            category_id = parse_int(request.form.get("category_id"), "Category", 1)
            if not db.session.get(Category, category_id):
                raise ValueError("Select a valid category.")
            supplier_id = request.form.get("supplier_id") or None
            if supplier_id and not db.session.get(Supplier, parse_int(supplier_id, "Supplier", 1)):
                raise ValueError("Select a valid supplier.")
            medicine.name = name
            medicine.sku = sku
            medicine.batch_number = request.form.get("batch_number", "").strip()
            medicine.description = request.form.get("description", "").strip() or None
            medicine.category_id = category_id
            medicine.supplier_id = int(supplier_id) if supplier_id else None
            medicine.quantity = parse_int(request.form.get("quantity"), "Quantity")
            medicine.reorder_level = parse_int(request.form.get("reorder_level"), "Reorder level")
            medicine.expiry_date = form_date(request.form.get("expiry_date"), "Expiry date")
            medicine.cost_price = parse_decimal(request.form.get("cost_price"), "Cost price")
            medicine.selling_price = parse_decimal(request.form.get("selling_price"), "Selling price")
            db.session.add(medicine)
            db.session.commit()
            flash("Medicine {} successfully.".format("updated" if medicine_id else "added"), "success")
            return redirect(url_for("medicines"))
        except ValueError as error:
            form_error(error)
        except Exception:
            db.session.rollback()
            raise
    return render_template(
        "medicine_form.html",
        medicine=medicine,
        categories=Category.query.order_by(Category.name).all(),
        suppliers=Supplier.query.order_by(Supplier.name).all(),
    )


@app.post("/medicines/<int:medicine_id>/delete")
@login_required
def medicine_delete(medicine_id):
    medicine = db.get_or_404(Medicine, medicine_id)
    if SaleItem.query.filter_by(medicine_id=medicine.id).first() or PurchaseItem.query.filter_by(
        medicine_id=medicine.id
    ).first():
        flash("This medicine has transaction history and cannot be deleted.", "warning")
    else:
        db.session.delete(medicine)
        db.session.commit()
        flash("Medicine deleted.", "success")
    return redirect(url_for("medicines"))


@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Category name is required.", "danger")
        elif Category.query.filter(func.lower(Category.name) == name.lower()).first():
            flash("That category already exists.", "warning")
        else:
            db.session.add(Category(name=name, description=request.form.get("description", "").strip()))
            db.session.commit()
            flash("Category added.", "success")
            return redirect(url_for("categories"))
    return render_template("categories.html", categories=Category.query.order_by(Category.name).all())


@app.post("/categories/<int:category_id>/edit")
@login_required
def category_edit(category_id):
    category = db.get_or_404(Category, category_id)
    name = request.form.get("name", "").strip()
    duplicate = Category.query.filter(
        func.lower(Category.name) == name.lower(), Category.id != category.id
    ).first()
    if not name:
        flash("Category name is required.", "danger")
    elif duplicate:
        flash("That category name is already in use.", "warning")
    else:
        category.name = name
        category.description = request.form.get("description", "").strip()
        db.session.commit()
        flash("Category updated.", "success")
    return redirect(url_for("categories"))


@app.post("/categories/<int:category_id>/delete")
@login_required
def category_delete(category_id):
    category = db.get_or_404(Category, category_id)
    if category.medicines:
        flash("Move the category's medicines before deleting it.", "warning")
    else:
        db.session.delete(category)
        db.session.commit()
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
            db.session.add(
                Supplier(
                    name=name,
                    contact_person=request.form.get("contact_person", "").strip(),
                    phone=request.form.get("phone", "").strip(),
                    email=request.form.get("email", "").strip(),
                    address=request.form.get("address", "").strip(),
                )
            )
            db.session.commit()
            flash("Supplier added.", "success")
            return redirect(url_for("suppliers"))
    return render_template("suppliers.html", suppliers=Supplier.query.order_by(Supplier.name).all())


@app.post("/suppliers/<int:supplier_id>/edit")
@login_required
def supplier_edit(supplier_id):
    supplier = db.get_or_404(Supplier, supplier_id)
    name = request.form.get("name", "").strip()
    if not name:
        flash("Supplier name is required.", "danger")
    else:
        supplier.name = name
        supplier.contact_person = request.form.get("contact_person", "").strip()
        supplier.phone = request.form.get("phone", "").strip()
        supplier.email = request.form.get("email", "").strip()
        supplier.address = request.form.get("address", "").strip()
        db.session.commit()
        flash("Supplier updated.", "success")
    return redirect(url_for("suppliers"))


@app.post("/suppliers/<int:supplier_id>/delete")
@login_required
def supplier_delete(supplier_id):
    supplier = db.get_or_404(Supplier, supplier_id)
    if supplier.medicines or Purchase.query.filter_by(supplier_id=supplier.id).first():
        flash("This supplier is linked to inventory or purchase history and cannot be deleted.", "warning")
    else:
        db.session.delete(supplier)
        db.session.commit()
        flash("Supplier deleted.", "success")
    return redirect(url_for("suppliers"))


@app.route("/purchases")
@login_required
def purchases():
    return render_template("purchases.html", purchases=Purchase.query.order_by(Purchase.purchased_at.desc()).limit(100).all())


@app.route("/purchases/new", methods=["GET", "POST"])
@login_required
def purchase_new():
    if request.method == "POST":
        try:
            medicine_ids = request.form.getlist("medicine_id[]")
            quantities = request.form.getlist("quantity[]")
            costs = request.form.getlist("unit_price[]")
            if not medicine_ids or len(medicine_ids) != len(quantities) or len(quantities) != len(costs):
                raise ValueError("Add at least one complete purchase item.")
            supplier_id = request.form.get("supplier_id") or None
            if supplier_id and not db.session.get(Supplier, parse_int(supplier_id, "Supplier", 1)):
                raise ValueError("Select a valid supplier.")
            reference = "PO-{}-{}".format(utcnow().strftime("%Y%m%d%H%M%S"), os.urandom(2).hex().upper())
            purchase = Purchase(supplier_id=int(supplier_id) if supplier_id else None, reference=reference)
            total = Decimal("0.00")
            for med_id, qty_value, cost_value in zip(medicine_ids, quantities, costs):
                med = db.session.get(Medicine, parse_int(med_id, "Medicine", 1))
                if not med:
                    raise ValueError("A selected medicine does not exist.")
                qty = parse_int(qty_value, "Quantity", 1)
                cost = parse_decimal(cost_value, "Unit cost")
                med.quantity += qty
                med.cost_price = cost
                purchase.items.append(PurchaseItem(medicine=med, quantity=qty, unit_cost=cost))
                total += qty * cost
            purchase.total = total
            db.session.add(purchase)
            db.session.commit()
            flash("Purchase recorded; stock levels have been updated.", "success")
            return redirect(url_for("purchases"))
        except ValueError as error:
            form_error(error)
    return render_template(
        "transaction_form.html",
        kind="purchase",
        medicines=Medicine.query.order_by(Medicine.name).all(),
        suppliers=Supplier.query.order_by(Supplier.name).all(),
    )


@app.route("/sales")
@login_required
def sales():
    return render_template("sales.html", sales=Sale.query.order_by(Sale.sold_at.desc()).limit(100).all())


@app.route("/sales/new", methods=["GET", "POST"])
@login_required
def sale_new():
    if request.method == "POST":
        try:
            medicine_ids = request.form.getlist("medicine_id[]")
            quantities = request.form.getlist("quantity[]")
            if not medicine_ids or len(medicine_ids) != len(quantities):
                raise ValueError("Add at least one complete sale item.")
            lines = []
            quantities_by_medicine = {}
            total = Decimal("0.00")
            for med_id, qty_value in zip(medicine_ids, quantities):
                med = db.session.get(Medicine, parse_int(med_id, "Medicine", 1))
                if not med:
                    raise ValueError("A selected medicine does not exist.")
                qty = parse_int(qty_value, "Quantity", 1)
                quantities_by_medicine[med.id] = quantities_by_medicine.get(med.id, 0) + qty
                lines.append((med, qty))
            for med, requested in ((db.session.get(Medicine, med_id), qty) for med_id, qty in quantities_by_medicine.items()):
                if med.is_expired:
                    raise ValueError("{} is expired and cannot be sold.".format(med.name))
                if med.quantity < requested:
                    raise ValueError("Insufficient stock for {} ({} available).".format(med.name, med.quantity))
            for med, qty in lines:
                total += med.selling_price * qty
            invoice = "INV-{}-{}".format(utcnow().strftime("%Y%m%d%H%M%S"), os.urandom(2).hex().upper())
            sale = Sale(invoice_number=invoice, customer_name=request.form.get("customer_name", "").strip() or None, total=total)
            for med, qty in lines:
                med.quantity -= qty
                sale.items.append(SaleItem(medicine=med, quantity=qty, unit_price=med.selling_price))
            db.session.add(sale)
            db.session.commit()
            flash("Sale completed and stock levels updated.", "success")
            return redirect(url_for("invoice", sale_id=sale.id))
        except ValueError as error:
            form_error(error)
    return render_template("transaction_form.html", kind="sale", medicines=Medicine.query.order_by(Medicine.name).all())


@app.route("/sales/<int:sale_id>/invoice")
@login_required
def invoice(sale_id):
    return render_template("invoice.html", sale=db.get_or_404(Sale, sale_id))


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
    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end, datetime.min.time())
    sale_rows = Sale.query.filter(Sale.sold_at >= start_dt, Sale.sold_at < end_dt).order_by(Sale.sold_at.desc()).all()
    purchase_rows = Purchase.query.filter(
        Purchase.purchased_at >= start_dt, Purchase.purchased_at < end_dt
    ).order_by(Purchase.purchased_at.desc()).all()
    return render_template(
        "reports.html",
        period=period,
        start=start,
        sales=sale_rows,
        purchases=purchase_rows,
        sales_total=sum((s.total for s in sale_rows), Decimal("0.00")),
        purchases_total=sum((p.total for p in purchase_rows), Decimal("0.00")),
    )


@app.cli.command("init-db")
def init_db():
    """Create all tables and a first admin account when one does not exist."""
    db.create_all()
    medicine_columns = {column["name"] for column in inspect(db.engine).get_columns("medicine")}
    if "batch_number" not in medicine_columns:
        db.session.execute(
            text("ALTER TABLE medicine ADD COLUMN batch_number VARCHAR(80) NOT NULL DEFAULT ''")
        )
        db.session.commit()
    if not User.query.filter_by(username=os.getenv("ADMIN_USERNAME", "admin")).first():
        username = os.getenv("ADMIN_USERNAME", "admin")
        password = os.getenv("ADMIN_PASSWORD", "")
        if not password:
            password = click.prompt("Create an admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 12:
            raise click.ClickException("Admin password must be at least 12 characters.")
        admin = User(username=username)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo("Database initialized. Admin username: {}".format(username))
    else:
        click.echo("Database tables are ready; admin account already exists.")


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
