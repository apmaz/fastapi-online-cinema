import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import aiosmtplib
from jinja2 import Environment, FileSystemLoader

from src.exceptions import BaseEmailError
from src.notifications import EmailSenderInterface


class EmailSender(EmailSenderInterface):

    def __init__(
        self,
        hostname: str,
        port: int,
        email: str,
        password: str,
        use_tls: bool,
        template_dir: str,
        activation_email_template_name: str,
        activation_complete_email_template_name: str,
        password_email_template_name: str,
        password_complete_email_template_name: str,
        reply_comment_template_name: str,
        like_comment_template_name: str,
        remove_item_from_order_template_name: str,
        order_payment_mismatch_refund_template_name: str,
        order_payment_success_template_name: str,
        order_payment_failed_template_name: str,
        order_payment_expired_template_name: str,
        order_payment_refund_template_name: str,
    ):
        self._hostname = hostname
        self._port = port
        self._email = email
        self._password = password
        self._use_tls = use_tls
        self._activation_email_template_name = activation_email_template_name
        self._activation_complete_email_template_name = (
            activation_complete_email_template_name
        )
        self._password_email_template_name = password_email_template_name
        self._password_complete_email_template_name = (
            password_complete_email_template_name
        )
        self._reply_comment_template_name = reply_comment_template_name
        self._like_comment_template_name = like_comment_template_name
        self._remove_item_from_order_template_name = (
            remove_item_from_order_template_name
        )
        self._order_payment_mismatch_refund_template_name = (
            order_payment_mismatch_refund_template_name
        )
        self._order_payment_success_template_name = order_payment_success_template_name
        self._order_payment_failed_template_name = order_payment_failed_template_name
        self._order_payment_expired_template_name = order_payment_expired_template_name
        self._order_payment_refund_template_name = order_payment_refund_template_name
        self._env = Environment(loader=FileSystemLoader(template_dir))

    async def _send_email(
        self, recipient: str, subject: str, html_content: str
    ) -> None:
        """
        Asynchronously send an email with the given subject and HTML content.

        Args:
            recipient (str): The recipient's email address.
            subject (str): The subject of the email.
            html_content (str): The HTML content of the email.

        Raises:
            BaseEmailError: If sending the email fails.
        """
        message = MIMEMultipart()
        message["From"] = self._email
        message["To"] = recipient
        message["Subject"] = subject
        message.attach(MIMEText(html_content, "html"))

        try:
            smtp = aiosmtplib.SMTP(
                hostname=self._hostname, port=self._port, start_tls=self._use_tls
            )
            await smtp.connect()
            if self._use_tls:
                await smtp.starttls()
            await smtp.login(self._email, self._password)
            await smtp.sendmail(self._email, [recipient], message.as_string())
            await smtp.quit()
        except aiosmtplib.SMTPException as error:
            logging.error(f"Failed to send email to {recipient}: {error}")
            raise BaseEmailError(f"Failed to send email to {recipient}: {error}")

    async def send_activation_email(self, email: str, activation_link: str) -> None:
        """
        Send an account activation email asynchronously.

        Args:
            email (str): The recipient's email address.
            activation_link (str): The activation link to be included in the email.
        """
        template = self._env.get_template(self._activation_email_template_name)
        html_content = template.render(email=email, activation_link=activation_link)
        subject = "Account Activation"
        await self._send_email(email, subject, html_content)

    async def send_activation_complete_email(self, email: str, login_link: str) -> None:
        """
        Send an account activation completion email asynchronously.

        Args:
            email (str): The recipient's email address.
            login_link (str): The login link to be included in the email.
        """
        template = self._env.get_template(self._activation_complete_email_template_name)
        html_content = template.render(email=email, login_link=login_link)
        subject = "Account Activated Successfully"
        await self._send_email(email, subject, html_content)

    async def send_password_reset_email(self, email: str, reset_link: str) -> None:
        """
        Send a password reset request email asynchronously.

        Args:
            email (str): The recipient's email address.
            reset_link (str): The reset link to be included in the email.
        """
        template = self._env.get_template(self._password_email_template_name)
        html_content = template.render(email=email, reset_link=reset_link)
        subject = "Password Reset Request"
        await self._send_email(email, subject, html_content)

    async def send_password_reset_complete_email(
        self, email: str, login_link: str
    ) -> None:
        """
        Send a password reset completion email asynchronously.

        Args:
            email (str): The recipient's email address.
            login_link (str): The login link to be included in the email.
        """
        template = self._env.get_template(self._password_complete_email_template_name)
        html_content = template.render(email=email, login_link=login_link)
        subject = "Your Password Has Been Successfully Reset"
        await self._send_email(email, subject, html_content)

    async def send_reply_comment_email(
        self,
        email: str,
        comment_link: str,
        sender_user_email: str,
    ) -> None:
        """
        Asynchronously send an email notification about a reply left on the comment.

        Args:
            email (str): The recipient's email address.
            comment_link (str): TLink to the comment.
            sender_user_email (str): The sender's email address.
        """
        template = self._env.get_template(self._reply_comment_template_name)
        html_content = template.render(
            email=email, comment_link=comment_link, sender_user_email=sender_user_email
        )
        subject = "You got a reply to your comment"
        await self._send_email(email, subject, html_content)

    async def send_like_comment_email(
        self,
        email: str,
        comment_link: str,
        sender_user_email: str,
    ) -> None:
        """
        Asynchronously send an email notification about a like reaction on a comment.

        Args:
            email (str): The recipient's email address.
            comment_link (str): TLink to the comment.
            sender_user_email (str): The sender's email address.
        """
        template = self._env.get_template(self._like_comment_template_name)
        html_content = template.render(
            email=email,
            comment_link=comment_link,
            sender_user_email=sender_user_email,
        )
        subject = "You got a like to your comment"
        await self._send_email(email, subject, html_content)

    async def notify_item_remove_from_order(
        self,
        email: str,
        movies_id: dict,
    ) -> None:
        """
         Asynchronously send an email notification about remove item (s) from order.

        Args:
            email (str): The recipient's email address.
            movies_id (dict): A dict of movies ids.
        """
        template = self._env.get_template(self._remove_item_from_order_template_name)
        html_content = template.render(
            email=email,
            movies_id=movies_id,
        )
        subject = "Information about your order"
        await self._send_email(email, subject, html_content)

    async def notify_order_payment_mismatch_refund(
        self,
        order_id: int,
        refund_amount: int,
        order_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's payment was
        refunded because the payment amount did not match the order amount.

        Args:
            order_id (int): The order's id.
            refund_amount (int): The refund amount.
            order_amount: (int) The order amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        template = self._env.get_template(
            self._order_payment_mismatch_refund_template_name
        )
        html_content = template.render(
            order_id=order_id,
            refund_amount=refund_amount,
            order_amount=order_amount,
            currency=currency,
            email=email,
        )
        subject = "Your payment has been refunded"
        await self._send_email(email, subject, html_content)

    async def notify_order_payment_success(
        self,
        order_id: int,
        payment_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was successful.

        Args:
            order_id (int): The order's id.
            payment_amount (int): The payment amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        template = self._env.get_template(self._order_payment_success_template_name)
        html_content = template.render(
            order_id=order_id,
            payment_amount=payment_amount,
            currency=currency,
            email=email,
        )
        subject = "Payment successful"
        await self._send_email(email, subject, html_content)

    async def notify_order_payment_failed(
        self,
        order_id: int,
        order_total_amount: int,
        currency: str,
        error_message: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was failed.

        Args:
            order_id (int): The order's id.
            order_total_amount (int): The order total amount.
            currency (str): The currency of amount.
            error_message (str): The error message.
            email (str): The recipient's email address.
        """
        template = self._env.get_template(self._order_payment_failed_template_name)
        html_content = template.render(
            order_id=order_id,
            order_total_amount=order_total_amount,
            currency=currency,
            error_message=error_message,
            email=email,
        )
        subject = "Payment was failed"
        await self._send_email(email, subject, html_content)

    async def notify_order_payment_expired(
        self,
        order_id: int,
        payment_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was expired.

        Args:
            order_id (int): The order's id.
            payment_amount (int): The payment amount..
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        template = self._env.get_template(self._order_payment_expired_template_name)
        html_content = template.render(
            order_id=order_id,
            payment_amount=payment_amount,
            currency=currency,
            email=email,
        )
        subject = "Payment was expired"
        await self._send_email(email, subject, html_content)

    async def notify_order_payment_refund(
        self,
        order_id: int,
        refund_amount: int,
        currency: str,
        email: str,
    ) -> None:
        """
        Asynchronously send an email notification that a user's
        payment was refunded.

        Args:
            order_id (int): The order's id.
            refund_amount (int): The payment refund amount.
            currency (str): The currency of amount.
            email (str): The recipient's email address.
        """
        template = self._env.get_template(self._order_payment_refund_template_name)
        html_content = template.render(
            order_id=order_id,
            refund_amount=refund_amount,
            currency=currency,
            email=email,
        )
        subject = "The payment was refunded"
        await self._send_email(email, subject, html_content)
