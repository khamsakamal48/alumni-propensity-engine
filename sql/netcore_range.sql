select min("Sent Date")::timestamp as first_sent, max("Sent Date")::timestamp as last_sent from detailed_report;
