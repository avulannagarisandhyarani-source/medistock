import os
import unittest
from datetime import date, timedelta

os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DATABASE_URL"] = "sqlite://"

from app import Category, Medicine, Supplier, User, app, db


class MediStockWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            admin = User(username="admin")
            admin.set_password("test-password")
            category = Category(name="Pain relief")
            supplier = Supplier(name="Main supplier")
            medicine = Medicine(
                name="Paracetamol",
                sku="MED-001",
                category=category,
                supplier=supplier,
                quantity=5,
                reorder_level=2,
                cost_price=2,
                selling_price=4,
            )
            expired = Medicine(
                name="Expired medicine",
                sku="MED-002",
                category=category,
                quantity=4,
                reorder_level=2,
                cost_price=1,
                selling_price=2,
                expiry_date=date.today() - timedelta(days=1),
            )
            db.session.add_all([admin, category, supplier, medicine, expired])
            db.session.commit()
        self.client = app.test_client()

    def sign_in(self):
        return self.client.post(
            "/login",
            data={"username": "admin", "password": "test-password"},
            follow_redirects=True,
        )

    def test_dashboard_requires_login_and_renders_after_login(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        response = self.sign_in()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Inventory alerts", response.data)

    def test_purchase_sale_invoice_and_stock_validation(self):
        self.sign_in()
        response = self.client.post(
            "/purchases/new",
            data={
                "supplier_id": "1",
                "medicine_id[]": "1",
                "quantity[]": "3",
                "unit_price[]": "2.50",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Purchase recorded", response.data)

        response = self.client.post(
            "/sales/new",
            data={
                "customer_name": "Test patient",
                "medicine_id[]": "1",
                "quantity[]": "4",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Test patient", response.data)
        self.assertIn(b"INV-", response.data)

        response = self.client.post(
            "/sales/new",
            data={"medicine_id[]": ["1", "1"], "quantity[]": ["3", "2"]},
            follow_redirects=True,
        )
        self.assertIn(b"Insufficient stock", response.data)
        with app.app_context():
            self.assertEqual(db.session.get(Medicine, 1).quantity, 4)

    def test_expired_medicines_are_alerted_and_cannot_be_sold(self):
        self.sign_in()
        response = self.client.get("/medicines?status=alerts")
        self.assertIn(b"Expired medicine", response.data)
        response = self.client.post(
            "/sales/new",
            data={"medicine_id[]": "2", "quantity[]": "1"},
            follow_redirects=True,
        )
        self.assertIn(b"is expired and cannot be sold", response.data)
        with app.app_context():
            self.assertEqual(db.session.get(Medicine, 2).quantity, 4)

    def test_daily_and_monthly_reports_render(self):
        self.sign_in()
        for period in ("daily", "monthly"):
            response = self.client.get("/reports?period=" + period)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Sales revenue", response.data)


if __name__ == "__main__":
    unittest.main()
