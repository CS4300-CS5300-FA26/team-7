# using regular expressions to find the link in the body of the email
import re

# split url into components retrieving the path.
from urllib.parse import urlparse
from django.contrib.auth import get_user_model

# get emails from the outbox
from django.core import mail
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class PasswordResetTests(TestCase):
    @classmethod
    # setup a user to test the password reset functionality
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="bob", email="bob@example.com", password="old-password-123"
        )

    # test that the login page has a link to the forgot password page
    def test_login_page_has_forgot_password_link(self):
        """Given I'm on the login screen, I can see the forgot password button."""
        response = self.client.get(reverse("login"))
        # passes if the response contains the link to the password reset page
        self.assertContains(response, reverse("password_reset"))

    # test that a registered email is sent a reset link
    def test_registered_email_is_sent_a_reset_link(self):
        """When I enter my account's email, then I am sent a link to reset my password."""
        response = self.client.post(
            reverse("password_reset"), {"email": "bob@example.com"}
        )

        # get path from the url in the email body, and check that it is a valid password reset link
        self.assertRedirects(response, reverse("password_reset_done"))
        # passes if only one email is sent
        self.assertEqual(len(mail.outbox), 1)
        # passes if the email was sent to the right address
        self.assertEqual(mail.outbox[0].to, ["bob@example.com"])
        # passes if the email body contains a link to the password reset page
        self.assertRegex(mail.outbox[0].body, r"https?://\S+/accounts/reset/\S+")

    # test that the email matching is case insensitive
    def test_email_match_is_case_insensitive(self):
        # enter form with an email in caps
        self.client.post(reverse("password_reset"), {"email": "BOB@Example.com"})
        # passes if only one email is sent
        self.assertEqual(len(mail.outbox), 1)

    # test that an unknown email is not sent a reset link
    def test_unknown_email_is_not_sent_anything(self):
        """When I enter an email not associated with a crate account, then no email is sent."""
        response = self.client.post(
            reverse("password_reset"), {"email": "nobody@example.com"}
        )

        # passes if no email is sent
        self.assertEqual(len(mail.outbox), 0)
        # passes if the response redirects to the password reset done page
        self.assertRedirects(response, reverse("password_reset_done"))

    # test that an invalid email format is rejected
    def test_invalid_email_format_is_rejected(self):
        response = self.client.post(
            reverse("password_reset"), {"email": "not-an-email"}
        )

        # passes if the response is 200, form was re-rendered with errors
        self.assertEqual(response.status_code, 200)
        # passes if no email was sent
        self.assertEqual(len(mail.outbox), 0)

    # helper function to get the path of the reset link from the email body
    def reset_link_path(self):
        self.client.post(reverse("password_reset"), {"email": "bob@example.com"})
        link = re.search(r"https?://\S+", mail.outbox[0].body).group(0)
        return urlparse(link).path

    # test that the reset link allows the user to set a new password
    def test_link_lets_user_set_a_new_password(self):
        # start request and get path from email
        path = self.reset_link_path()

        # follow the link
        response = self.client.get(path, follow=True)
        # passes if the form was rendered successfully and the response is 200
        self.assertEqual(response.status_code, 200)
        # get the address of the form
        form_url = response.redirect_chain[-1][0]

        # submit the form with a new password
        response = self.client.post(
            form_url,
            {
                "new_password1": "BrandNewPass-9876!",
                "new_password2": "BrandNewPass-9876!",
            },
        )

        # passes if redirected to password reset complete page
        self.assertRedirects(response, reverse("password_reset_complete"))
        # get new data for the user
        self.user.refresh_from_db()
        # passes if the new password was set successfully and the old password is no longer valid
        self.assertTrue(self.user.check_password("BrandNewPass-9876!"))
        self.assertFalse(self.user.check_password("old-password-123"))

    # test that mismatched passwords are rejected and the old password remains valid
    def test_mismatched_passwords_are_rejected(self):
        path = self.reset_link_path()
        response = self.client.get(path, follow=True)
        form_url = response.redirect_chain[-1][0]

        # submit the form with mismatched passwords
        response = self.client.post(
            form_url,
            {
                "new_password1": "BrandNewPass-9876!",
                "new_password2": "different-pass-123",
            },
        )

        # passes if the form is re-rendered with errors and the response is 200
        self.assertEqual(response.status_code, 200)
        # refresh the user data from the database
        self.user.refresh_from_db()
        # passes if the old password is still valid and the new passwords aren't
        self.assertTrue(self.user.check_password("old-password-123"))
        self.assertFalse(self.user.check_password("BrandNewPass-9876!"))
        self.assertFalse(self.user.check_password("different-pass-123"))

    # test that the reset link cannot be reused after a successful password reset
    def test_link_cannot_be_reused(self):
        path = self.reset_link_path()
        response = self.client.get(path, follow=True)
        form_url = response.redirect_chain[-1][0]
        # submit the form with a new password
        self.client.post(
            form_url,
            {
                "new_password1": "BrandNewPass-9876!",
                "new_password2": "BrandNewPass-9876!",
            },
        )

        # try to use the same link again
        response = self.client.get(path)
        # passes if the link is expired and the response contains the "Link Expired" message
        self.assertContains(response, "Link Expired")

    # test that a garbage link is rejected
    def test_garbage_link_is_rejected(self):
        # send a bad link
        response = self.client.get("/accounts/reset/abc/not-a-real-token/")
        # passes if the response contains the "Link Expired" message
        self.assertContains(response, "Link Expired")
