import os
import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from boto3.dynamodb.types import TypeDeserializer

os.environ["SECRET_KEY"] = "test-aws-secret"
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
os.environ["DYNAMODB_TABLE"] = "MediStock"
os.environ["AWS_EC2_METADATA_DISABLED"] = "true"

from moto import mock_aws

aws_mock = mock_aws()
aws_mock.start()

import aws_app


class DynamoDBWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        aws_app.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, SESSION_COOKIE_SECURE=False)
        aws_app.dynamodb.create_table(
            TableName="MediStock",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        topic = aws_app.sns.create_topic(Name="MediStock-Test-LowStock")
        aws_app.app.config["SNS_TOPIC_ARN"] = topic["TopicArn"]
        deserializer = TypeDeserializer()

        def native_map(values):
            return {key: deserializer.deserialize(value) for key, value in values.items()}

        def transact_in_moto(TransactItems):
            for action in TransactItems:
                operation, values = next(iter(action.items()))
                if operation == "Update":
                    aws_app.table.update_item(
                        Key=native_map(values["Key"]),
                        UpdateExpression=values["UpdateExpression"],
                        ConditionExpression=values["ConditionExpression"],
                        ExpressionAttributeNames=values.get("ExpressionAttributeNames", {}),
                        ExpressionAttributeValues=native_map(
                            values.get("ExpressionAttributeValues", {})
                        ),
                    )
                elif operation == "Put":
                    aws_app.table.put_item(
                        Item=native_map(values["Item"]),
                        ConditionExpression=values.get("ConditionExpression"),
                    )

        aws_app.ddb_client.transact_write_items = transact_in_moto

    @classmethod
    def tearDownClass(cls):
        aws_mock.stop()

    def setUp(self):
        for item in aws_app.list_entities("USER") + aws_app.list_entities("CATEGORY") + \
                aws_app.list_entities("SUPPLIER") + aws_app.list_entities("MEDICINE") + \
                aws_app.list_entities("PURCHASE") + aws_app.list_entities("SALE"):
            aws_app.table.delete_item(Key=aws_app.entity_key(item["entity_type"], item["entity_id"]))
        aws_app.put_entity(
            {
                **aws_app.entity_key("USER", "admin"),
                "entity_id": "admin",
                "entity_type": "USER",
                "GSI1PK": "USER",
                "GSI1SK": "admin",
                "username": "admin",
                "password_hash": aws_app.generate_password_hash("test-password"),
            }
        )
        aws_app.put_entity(
            {
                **aws_app.entity_key("CATEGORY", "category-1"),
                "entity_id": "category-1",
                "entity_type": "CATEGORY",
                "GSI1PK": "CATEGORY",
                "GSI1SK": "pain relief",
                "name": "Pain relief",
                "description": "",
            }
        )
        aws_app.put_entity(
            {
                **aws_app.entity_key("SUPPLIER", "supplier-1"),
                "entity_id": "supplier-1",
                "entity_type": "SUPPLIER",
                "GSI1PK": "SUPPLIER",
                "GSI1SK": "main supplier",
                "name": "Main supplier",
                "contact_person": "",
                "phone": "",
                "email": "",
                "address": "",
            }
        )
        for medicine_id, name, quantity, expiry in (
            ("medicine-1", "Paracetamol", 5, None),
            ("medicine-2", "Expired medicine", 4, (date.today() - timedelta(days=1)).isoformat()),
        ):
            medicine = {
                **aws_app.entity_key("MEDICINE", medicine_id),
                "entity_id": medicine_id,
                "entity_type": "MEDICINE",
                "GSI1PK": "MEDICINE",
                "GSI1SK": name.casefold(),
                "name": name,
                "sku": medicine_id.upper(),
                "batch_number": "LOT-{}".format(medicine_id[-1]),
                "description": "",
                "category_id": "category-1",
                "supplier_id": "supplier-1",
                "quantity": quantity,
                "reorder_level": 2,
                "cost_price": Decimal("2.00"),
                "selling_price": Decimal("4.00"),
            }
            if expiry:
                medicine["expiry_date"] = expiry
            aws_app.put_entity(medicine)
        self.client = aws_app.app.test_client()

    def sign_in(self):
        return self.client.post(
            "/login",
            data={"username": "admin", "password": "test-password"},
            follow_redirects=True,
        )

    def test_inventory_pages_and_expiry_alert_render(self):
        self.sign_in()
        self.assertIn(b"Paracetamol", self.client.get("/medicines").data)
        self.assertIn(b"LOT-1", self.client.get("/medicines").data)
        self.assertIn(b"Expired medicine", self.client.get("/medicines?status=alerts").data)
        self.assertIn(b"category-1", self.client.get("/categories").data)
        self.assertIn(b"supplier-1", self.client.get("/suppliers").data)
        self.assertEqual(self.client.get("/reports?period=monthly").status_code, 200)

    def test_medicine_form_persists_batch_number(self):
        self.sign_in()
        response = self.client.post(
            "/medicines/new",
            data={
                "name": "Amoxicillin",
                "sku": "AMOX-001",
                "batch_number": "BATCH-2026-07",
                "category_id": "category-1",
                "supplier_id": "supplier-1",
                "quantity": "12",
                "reorder_level": "4",
                "cost_price": "3.25",
                "selling_price": "5.50",
                "expiry_date": "",
            },
            follow_redirects=True,
        )
        self.assertIn(b"BATCH-2026-07", response.data)
        medicine = next(
            item for item in aws_app.list_entities("MEDICINE") if item["sku"] == "AMOX-001"
        )
        self.assertEqual(medicine["batch_number"], "BATCH-2026-07")

    def test_purchase_and_transactional_sale_update_stock(self):
        self.sign_in()
        response = self.client.post(
            "/purchases/new",
            data={
                "supplier_id": "supplier-1",
                "medicine_id[]": "medicine-1",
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
                "medicine_id[]": "medicine-1",
                "quantity[]": "4",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Test patient", response.data)
        self.assertIn(b"INV-", response.data)
        self.assertIn(b"LOT-1", response.data)
        stock = aws_app.get_entity("MEDICINE", "medicine-1")["quantity"]
        self.assertEqual(stock, Decimal("4"))

    def test_rejects_overselling_and_expired_stock(self):
        self.sign_in()
        response = self.client.post(
            "/sales/new",
            data={"medicine_id[]": ["medicine-1", "medicine-1"], "quantity[]": ["3", "3"]},
            follow_redirects=True,
        )
        self.assertIn(b"Insufficient stock", response.data)
        response = self.client.post(
            "/sales/new",
            data={"medicine_id[]": "medicine-2", "quantity[]": "1"},
            follow_redirects=True,
        )
        self.assertIn(b"is expired and cannot be sold", response.data)
        self.assertEqual(aws_app.get_entity("MEDICINE", "medicine-1")["quantity"], Decimal("5"))

    def test_low_stock_crossing_publishes_sns_alert(self):
        self.sign_in()
        with patch.object(aws_app.sns, "publish", wraps=aws_app.sns.publish) as publish:
            response = self.client.post(
                "/sales/new",
                data={"medicine_id[]": "medicine-1", "quantity[]": "3"},
                follow_redirects=True,
            )
        self.assertIn(b"INV-", response.data)
        publish.assert_called_once()


if __name__ == "__main__":
    unittest.main()
