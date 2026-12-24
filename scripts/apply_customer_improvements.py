from pathlib import Path
import re

main = Path("lib/main.dart")
s = main.read_text()
s = s.replace(
    "import 'package:shared_preferences/shared_preferences.dart';",
    "import 'package:shared_preferences/shared_preferences.dart';\nimport 'package:flutter_contacts/flutter_contacts.dart';"
)
s = s.replace(r";\n              final c", ";\n              final c")
s = s.replace("VoidCallback changed) => Padding(", "[VoidCallback? changed]) => Padding(")
s = s.replace("onChanged: (_) => changed()));", "onChanged: (_) => changed?.call()));")

if "void deleteCustomer(String customerId)" not in s:
    s = s.replace(
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }",
        "  void pay(Debt debt, double amount) {\n    debt.paid = (debt.paid + amount).clamp(0, debt.amount).toDouble();\n    save();\n  }\n\n  void deleteCustomer(String customerId) {\n    customers.removeWhere((c) => c.id == customerId);\n    debts.removeWhere((d) => d.customerId == customerId);\n    save();\n  }"
    )

customers_page = r'''
class CustomersPage extends StatelessWidget {
  const CustomersPage({super.key, required this.store});
  final AppStore store;
  @override
  Widget build(BuildContext context) => store.customers.isEmpty
    ? const Center(child: Text('Nenhum cliente cadastrado. Toque em Cliente para começar.'))
    : ListView(padding: const EdgeInsets.all(12), children: store.customers.map((c) {
      final balance = store.debts.where((d) => d.customerId == c.id).fold(0.0, (s, d) => s + d.balance);
      return Card(color: Colors.white, child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.person)),
        title: Text(c.name),
        subtitle: Text('${c.phone.isEmpty ? "Sem WhatsApp cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
        isThreeLine: true,
        trailing: PopupMenuButton<String>(
          tooltip: 'Opções do cliente',
          onSelected: (value) async {
            if (value == 'delete') await _confirmDeleteCustomer(context, store, c, balance);
          },
          itemBuilder: (_) => const [
            PopupMenuItem(value: 'delete', child: Row(children: [
              Icon(Icons.delete_outline, color: Colors.red), SizedBox(width: 8), Text('Excluir cliente'),
            ])),
          ],
        ),
        onTap: () => showDialog(context: context, builder: (_) => AlertDialog(
          title: Text(c.name),
          content: Text('WhatsApp / telefone: ${c.phone.isEmpty ? "Não cadastrado" : c.phone} - Saldo em aberto: ${money.format(balance)}'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fechar')),
            TextButton.icon(
              onPressed: () { Navigator.pop(context); _confirmDeleteCustomer(context, store, c, balance); },
              icon: const Icon(Icons.delete_outline, color: Colors.red),
              label: const Text('Excluir', style: TextStyle(color: Colors.red)),
            ),
          ],
        )),
      ));
    }).toList());
}

Future<void> _confirmDeleteCustomer(BuildContext context, AppStore store, Customer customer, double balance) async {
  final linkedDebts = store.debts.where((d) => d.customerId == customer.id).length;
  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => AlertDialog(
    title: const Text('Excluir cliente?'),
    content: Text('Deseja excluir ${customer.name}? Esta ação também apagará ${linkedDebts} fiado(s) vinculado(s), incluindo o saldo de ${money.format(balance)}. Não será possível desfazer.'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton.tonal(
        style: FilledButton.styleFrom(foregroundColor: Colors.red),
        onPressed: () => Navigator.pop(dialogContext, true),
        child: const Text('Excluir tudo'),
      ),
    ],
  ));
  if (ok == true) {
    store.deleteCustomer(customer.id);
    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Cliente e fiados vinculados excluídos.')));
  }
}
'''
s, count = re.subn(r'class CustomersPage extends StatelessWidget \{.*?(?=\nclass DebtsPage extends StatelessWidget \{)', customers_page, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar a tela de clientes.")

add_customer = r'''
Future<void> _addCustomer(BuildContext context, AppStore store) async {
  final name = TextEditingController();
  final phone = TextEditingController();

  Future<void> chooseContact(BuildContext dialogContext, StateSetter setDialogState) async {
    try {
      final granted = await FlutterContacts.requestPermission(readonly: true);
      if (!granted) {
        if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Permita o acesso aos contatos para escolher um WhatsApp.')));
        return;
      }
      final contacts = await FlutterContacts.getContacts(withProperties: true);
      final withPhone = contacts.where((contact) => contact.phones.isNotEmpty).toList()
        ..sort((a, b) => a.displayName.toLowerCase().compareTo(b.displayName.toLowerCase()));
      if (!dialogContext.mounted) return;
      if (withPhone.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Nenhum contato com telefone foi encontrado.')));
        return;
      }
      final selected = await showModalBottomSheet<Contact>(
        context: dialogContext,
        isScrollControlled: true,
        builder: (sheetContext) => SafeArea(child: SizedBox(
          height: MediaQuery.of(sheetContext).size.height * .75,
          child: Column(children: [
            const Padding(padding: EdgeInsets.all(16), child: Text('Escolher dos contatos', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold))),
            Expanded(child: ListView.builder(
              itemCount: withPhone.length,
              itemBuilder: (_, i) {
                final contact = withPhone[i];
                return ListTile(
                  leading: const CircleAvatar(child: Icon(Icons.person_outline)),
                  title: Text(contact.displayName.isEmpty ? 'Contato sem nome' : contact.displayName),
                  subtitle: Text(contact.phones.first.number),
                  onTap: () => Navigator.pop(sheetContext, contact),
                );
              },
            )),
          ]),
        )),
      );
      if (selected != null) {
        setDialogState(() {
          name.text = selected.displayName;
          phone.text = selected.phones.first.number;
        });
      }
    } catch (_) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Não foi possível acessar os contatos. Verifique a permissão do aplicativo.')));
    }
  }

  final ok = await showDialog<bool>(context: context, builder: (dialogContext) => StatefulBuilder(builder: (dialogContext, setDialogState) => AlertDialog(
    title: const Text('Novo cliente'),
    content: Column(mainAxisSize: MainAxisSize.min, children: [
      TextField(controller: name, decoration: const InputDecoration(labelText: 'Nome do cliente')),
      TextField(
        controller: phone,
        keyboardType: TextInputType.phone,
        decoration: InputDecoration(
          labelText: 'WhatsApp / telefone',
          suffixIcon: IconButton(
            tooltip: 'Buscar nos contatos',
            onPressed: () => chooseContact(dialogContext, setDialogState),
            icon: const Icon(Icons.contacts_outlined),
          ),
        ),
      ),
      const SizedBox(height: 6),
      Align(alignment: Alignment.centerRight, child: TextButton.icon(
        onPressed: () => chooseContact(dialogContext, setDialogState),
        icon: const Icon(Icons.contact_phone_outlined),
        label: const Text('Buscar nos contatos salvos'),
      )),
    ]),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('Cancelar')),
      FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('Salvar')),
    ],
  )));
  if (ok == true && name.text.trim().isNotEmpty) store.addCustomer(name.text.trim(), phone.text.trim());
  name.dispose();
  phone.dispose();
}
'''
s, count = re.subn(r'Future<void> _addCustomer\(BuildContext context, AppStore store\) async \{.*?(?=\nFuture<void> _addDebt\()', add_customer, s, count=1, flags=re.S)
if count != 1:
    raise SystemExit("Não foi possível atualizar o cadastro de clientes.")
main.write_text(s)

pubspec = Path("pubspec.yaml")
p = pubspec.read_text()
if "flutter_contacts:" not in p:
    p = p.replace("  shared_preferences: ^2.2.3", "  shared_preferences: ^2.2.3\n  flutter_contacts: ^1.1.9+2")
pubspec.write_text(p)
print("Tela de clientes e seleção de contatos atualizadas.")
